# DESIGN.md — approval-service

## Data model

### `approval_requests`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID (string) | Primary key, generated server-side |
| `workspace_id` | string | Tenant identifier; all queries are scoped to it |
| `source_type` | enum | `publication`, `scenario`, `edit`, `external` |
| `source_id` | string | Opaque external identifier; not validated |
| `title` | string | Human-readable label |
| `description` | text | Optional free-text |
| `status` | enum | `pending` → `approved` / `rejected` / `cancelled` |
| `reviewer_user_ids` | text | Comma-separated list of external user IDs |
| `created_by` | string | User ID extracted from the auth token |
| `created_at` | timestamptz | Immutable creation time |
| `updated_at` | timestamptz | Updated on every state change |
| `idempotency_key` | string | Optional client-supplied key; unique per workspace |

### `audit_entries`

Append-only table. One row per state change (including `created`).

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID | Primary key |
| `request_id` | UUID FK | References `approval_requests` |
| `action` | string | `created`, `approved`, `rejected`, `cancelled` |
| `actor_id` | string | User who performed the action |
| `comment` | text | Optional reason / comment |
| `created_at` | timestamptz | Immutable |

## Service boundaries

`approval-service` owns only the approval lifecycle. It receives external identifiers (`workspace_id`, `source_id`, `reviewer_user_ids`) as opaque strings and does not validate their existence. Neighbouring services (content, users, workspaces) are out of scope.

```
Client ──▶ approval-service ──▶ PostgreSQL / SQLite
                            └──▶ Event publisher (log / broker)
```

## Idempotency

Clients may include an `idempotency_key` in the create request body. The key is stored and indexed under a unique constraint `(workspace_id, idempotency_key)`.

If a request arrives with a key that already exists for the workspace, the existing record is returned with HTTP 201 — no duplicate is created. A narrow race condition (two concurrent creates with the same key) is handled by catching the `IntegrityError` from the database and re-fetching the existing row.

Requests without an idempotency key are always inserted as new rows (the constraint allows multiple `NULL` values per workspace in SQL).

## State machine

```
          ┌───────────┐
          │  pending  │
          └─────┬─────┘
    ┌───────────┼───────────┐
    ▼           ▼           ▼
approved    rejected    cancelled
```

Once a request reaches a final state (`approved`, `rejected`, `cancelled`) any further attempt to change state returns `HTTP 409 Conflict`. This is enforced in the service layer before the database write.

## Audit trail

Every successful mutation appends an `AuditEntry` row with the `actor_id` (from the auth token) and an optional comment/reason. The audit log is returned inline with each `ApprovalRequestOut` response, giving callers a complete history without an additional request.

## Events / integration

Each state change publishes a domain event. The event contract is minimal and contains only opaque identifiers — no secrets, emails, tokens, storage keys, signed URLs, provider URLs, or raw payloads.

**Events emitted:**

| Event name | Trigger |
|------------|---------|
| `approval_request.created` | New request created |
| `approval_request.approved` | Request approved |
| `approval_request.rejected` | Request rejected |
| `approval_request.cancelled` | Request cancelled |

The `EventPublisher` interface is a simple async abstraction. The current implementation writes structured log lines (`EVENTS_BACKEND=log`). To switch to a real broker (Kafka, RabbitMQ, SNS/SQS), implement the interface and update the factory in `events.py` — no other code changes required.

## Auth design

The auth stub maps a static Bearer token to a `(workspace_id, user_id, set[action])` triple. The workspace from the token is compared to the `workspace_id` URL path parameter; a mismatch returns `HTTP 403`. This enforces workspace isolation at the auth layer in addition to the database-level scoping.

In production this stub would be replaced by JWT validation (signature + expiry + claims) or an introspection call to a dedicated identity service. The `AuthContext` dataclass is the only coupling point; swapping the provider requires changing only `auth.py`.

## Known trade-offs and limitations

1. **Reviewer IDs stored as a string** — comma-separated is simple but makes querying by reviewer harder. A separate `approval_request_reviewers` join table would be more correct for larger-scale filtering.

2. **No enforcement of reviewer identity** — any authenticated user with `approval:decide` can approve/reject, regardless of whether they are in `reviewer_user_ids`. Adding that check requires a real user-service call or propagating reviewer validation into the token.

3. **SQLite in tests and local default** — SQLite does not enforce foreign-key constraints by default and has limited `ALTER TABLE` support (handled via `render_as_batch=True` in Alembic). Production should use PostgreSQL.

4. **Single-process events** — the log-based publisher is in-process and synchronous. Delivery guarantees (at-least-once, ordering) require a proper broker and outbox pattern.

5. **No soft-delete** — cancelled requests remain visible. If physical deletion is needed, add a `deleted_at` column and filter it everywhere.

6. **Static token auth** — suitable only for local development and demos; must be replaced before any real deployment.
