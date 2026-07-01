"""Tests for approve / reject / cancel decision endpoints."""
import pytest
from httpx import AsyncClient

from tests.conftest import WS1, make_create_body

BASE = f"/api/v1/workspaces/{WS1}/approval-requests"


async def _create(client: AsyncClient, auth_headers: dict) -> str:
    resp = await client.post(BASE, json=make_create_body(), headers=auth_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# Approve
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_approve_pending_request(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/approve",
        json={"comment": "Looks good"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "approved"
    actions = [e["action"] for e in data["auditEntries"]]
    assert "approved" in actions


@pytest.mark.asyncio
async def test_approve_without_comment(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"


# ---------------------------------------------------------------------------
# Reject
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reject_pending_request(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/reject",
        json={"reason": "Brand tone is wrong"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"


@pytest.mark.asyncio
async def test_reject_requires_reason(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(f"{BASE}/{req_id}/reject", json={}, headers=auth_headers)
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Cancel
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cancel_pending_request(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/cancel",
        json={"reason": "Draft was removed"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


# ---------------------------------------------------------------------------
# Final-state guard — no re-transitions after a final decision
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_cannot_approve_already_approved(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    await client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth_headers)
    resp = await client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth_headers)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_cannot_reject_approved(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    await client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/reject", json={"reason": "oops"}, headers=auth_headers
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_cannot_cancel_rejected(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    await client.post(f"{BASE}/{req_id}/reject", json={"reason": "no"}, headers=auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/cancel", json={"reason": "too late"}, headers=auth_headers
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_cannot_approve_cancelled(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    await client.post(
        f"{BASE}/{req_id}/cancel", json={"reason": "removed"}, headers=auth_headers
    )
    resp = await client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth_headers)
    assert resp.status_code == 409


# ---------------------------------------------------------------------------
# Permission checks
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_decide_requires_decide_permission(client: AsyncClient, auth_headers, readonly_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(f"{BASE}/{req_id}/approve", json={}, headers=readonly_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_cancel_requires_cancel_permission(client: AsyncClient, auth_headers, readonly_headers):
    req_id = await _create(client, auth_headers)
    resp = await client.post(
        f"{BASE}/{req_id}/cancel", json={"reason": "x"}, headers=readonly_headers
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Audit trail completeness
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_audit_trail(client: AsyncClient, auth_headers):
    req_id = await _create(client, auth_headers)
    await client.post(f"{BASE}/{req_id}/approve", json={"comment": "ok"}, headers=auth_headers)

    resp = await client.get(f"{BASE}/{req_id}", headers=auth_headers)
    entries = resp.json()["auditEntries"]
    actions = [e["action"] for e in entries]
    assert actions == ["created", "approved"]
    # All entries have an actorId
    for entry in entries:
        assert entry["actorId"]
