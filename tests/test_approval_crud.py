"""CRUD tests for approval requests."""
import pytest
from httpx import AsyncClient

from tests.conftest import WS1, WS2, make_create_body

BASE = f"/api/v1/workspaces/{WS1}/approval-requests"
BASE_WS2 = f"/api/v1/workspaces/{WS2}/approval-requests"


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_approval_request(client: AsyncClient, auth_headers):
    resp = await client.post(BASE, json=make_create_body(), headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "pending"
    assert data["sourceType"] == "publication"
    assert data["workspaceId"] == WS1
    assert len(data["auditEntries"]) == 1
    assert data["auditEntries"][0]["action"] == "created"


@pytest.mark.asyncio
async def test_create_requires_auth(client: AsyncClient):
    resp = await client.post(BASE, json=make_create_body())
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_requires_create_permission(client: AsyncClient, readonly_headers):
    resp = await client.post(BASE, json=make_create_body(), headers=readonly_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_validates_reviewer_ids(client: AsyncClient, auth_headers):
    body = make_create_body(reviewerUserIds=[])
    resp = await client.post(BASE, json=body, headers=auth_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_all_source_types(client: AsyncClient, auth_headers):
    for src_type in ("publication", "scenario", "edit", "external"):
        body = make_create_body(sourceType=src_type, sourceId=f"{src_type}_001")
        resp = await client.post(BASE, json=body, headers=auth_headers)
        assert resp.status_code == 201, f"Failed for sourceType={src_type}"
        assert resp.json()["sourceType"] == src_type


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_idempotent_create(client: AsyncClient, auth_headers):
    body = make_create_body(idempotencyKey="idem-key-001")
    resp1 = await client.post(BASE, json=body, headers=auth_headers)
    resp2 = await client.post(BASE, json=body, headers=auth_headers)
    assert resp1.status_code == 201
    assert resp2.status_code == 201
    # Same id returned — no duplicate created
    assert resp1.json()["id"] == resp2.json()["id"]


@pytest.mark.asyncio
async def test_no_idempotency_key_creates_duplicates(client: AsyncClient, auth_headers):
    body = make_create_body()
    resp1 = await client.post(BASE, json=body, headers=auth_headers)
    resp2 = await client.post(BASE, json=body, headers=auth_headers)
    assert resp1.status_code == resp2.status_code == 201
    assert resp1.json()["id"] != resp2.json()["id"]


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_approval_requests(client: AsyncClient, auth_headers):
    # Create 3 requests
    for i in range(3):
        await client.post(BASE, json=make_create_body(title=f"Request {i}"), headers=auth_headers)

    resp = await client.get(BASE, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 3


@pytest.mark.asyncio
async def test_list_pagination(client: AsyncClient, auth_headers):
    for i in range(5):
        await client.post(BASE, json=make_create_body(title=f"Req {i}"), headers=auth_headers)

    resp = await client.get(BASE + "?limit=2&offset=0", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 5
    assert len(data["items"]) == 2

    resp2 = await client.get(BASE + "?limit=2&offset=2", headers=auth_headers)
    assert len(resp2.json()["items"]) == 2


@pytest.mark.asyncio
async def test_list_requires_read_permission(client: AsyncClient):
    resp = await client.get(BASE)
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Workspace isolation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_workspace_isolation(client: AsyncClient, auth_headers, ws2_headers):
    # Create in WS1
    await client.post(BASE, json=make_create_body(title="WS1 request"), headers=auth_headers)

    # List from WS2 should be empty
    resp = await client.get(BASE_WS2, headers=ws2_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_cannot_access_other_workspace(client: AsyncClient, auth_headers):
    """WS1 token cannot list WS2 requests."""
    resp = await client.get(BASE_WS2, headers=auth_headers)
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Get single
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_approval_request(client: AsyncClient, auth_headers):
    create_resp = await client.post(BASE, json=make_create_body(), headers=auth_headers)
    req_id = create_resp.json()["id"]

    resp = await client.get(f"{BASE}/{req_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == req_id


@pytest.mark.asyncio
async def test_get_nonexistent_returns_404(client: AsyncClient, auth_headers):
    resp = await client.get(f"{BASE}/nonexistent-id", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_cannot_get_other_workspace_request(client: AsyncClient, auth_headers, ws2_headers):
    """A request created in WS1 is not retrievable from WS2 path."""
    create_resp = await client.post(BASE, json=make_create_body(), headers=auth_headers)
    req_id = create_resp.json()["id"]

    resp = await client.get(f"{BASE_WS2}/{req_id}", headers=ws2_headers)
    assert resp.status_code == 404
