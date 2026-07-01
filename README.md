# approval-service

Backend service for content approval workflows. Accepts approval requests, tracks decisions, and emits domain events.

---

## Quick start (SQLite, no Docker)

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements-dev.txt

# 3. Copy environment file
cp .env.example .env

# 4. Run database migrations
alembic upgrade head

# 5. Start the server
uvicorn approval_service.main:app --reload --port 8000
```

API docs are available at http://localhost:8000/redoc (or `/docs` when `DEBUG=true`).

---

## Quick start (Docker Compose + PostgreSQL)

```bash
docker compose up --build
```

The service will be available at http://localhost:8000.

---

## Running tests

```bash
# All tests with coverage report
pytest --cov=approval_service --cov-report=term-missing

# Single test file
pytest tests/test_decisions.py -v
```

Tests use an in-memory SQLite database and never hit the network.

---

## Auth stub

For local development the service uses a static token registry configured via the `AUTH_TOKENS` environment variable.

### Header format

```
Authorization: Bearer <token>
```

### Token registry format (`AUTH_TOKENS`)

Comma-separated entries, each with the form:

```
<token>:<workspace_id>:<user_id>:<action1>+<action2>+...
```

**Example:**

```
AUTH_TOKENS=devtoken:ws_1:usr_1:approval:read+approval:create+approval:decide+approval:cancel,readonly:ws_1:usr_2:approval:read
```

### Available actions

| Action            | Grants access to               |
|-------------------|-------------------------------|
| `approval:read`   | GET requests (list / get)     |
| `approval:create` | POST (create)                 |
| `approval:decide` | POST …/approve, …/reject      |
| `approval:cancel` | POST …/cancel                 |

> In a real deployment this stub would be replaced by JWT validation or an introspection call to an identity service.

---

## API reference

| Method | Path | Action required |
|--------|------|-----------------|
| GET | `/health` | — |
| GET | `/ready` | — |
| POST | `/api/v1/workspaces/{workspace_id}/approval-requests` | `approval:create` |
| GET | `/api/v1/workspaces/{workspace_id}/approval-requests` | `approval:read` |
| GET | `/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}` | `approval:read` |
| POST | `/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/approve` | `approval:decide` |
| POST | `/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/reject` | `approval:decide` |
| POST | `/api/v1/workspaces/{workspace_id}/approval-requests/{request_id}/cancel` | `approval:cancel` |

### Create request body

```json
{
  "sourceType": "publication",
  "sourceId": "pub_123",
  "title": "Instagram reel draft",
  "description": "Needs final approval",
  "reviewerUserIds": ["usr_1", "usr_2"],
  "idempotencyKey": "optional-client-key"
}
```

`sourceType` is one of: `publication`, `scenario`, `edit`, `external`.

### Decision bodies

```json
// approve
{ "comment": "Approved" }

// reject
{ "reason": "Brand tone is wrong" }

// cancel
{ "reason": "Draft was removed" }
```

### Pagination (list endpoint)

```
GET /api/v1/workspaces/{workspace_id}/approval-requests?offset=0&limit=50
```

---

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `sqlite+aiosqlite:///./approval_service.db` | SQLAlchemy async URL |
| `APP_ENV` | `development` | `development` / `testing` / `production` |
| `DEBUG` | `false` | Enables `/docs` endpoint and SQL echo |
| `AUTH_TOKENS` | (see `.env.example`) | Static token registry for the auth stub |
| `EVENTS_BACKEND` | `log` | `log` (structured log) or `noop` |
