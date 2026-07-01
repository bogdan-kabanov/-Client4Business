"""Shared pytest fixtures."""
import asyncio
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from approval_service.auth import _TOKEN_REGISTRY, AuthContext
from approval_service.database import Base, get_db
from approval_service.events import EventPublisher, NoopEventPublisher, get_publisher
from approval_service.main import app

# ---------------------------------------------------------------------------
# In-memory SQLite for tests
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def create_test_tables():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(autouse=True)
async def clean_tables():
    """Truncate all tables between tests to keep them isolated."""
    yield
    async with test_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


# ---------------------------------------------------------------------------
# App overrides
# ---------------------------------------------------------------------------

async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session


def override_get_publisher() -> EventPublisher:
    return NoopEventPublisher()


app.dependency_overrides[get_db] = override_get_db
app.dependency_overrides[get_publisher] = override_get_publisher


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

WS1 = "ws_test_1"
WS2 = "ws_test_2"
USER1 = "usr_test_1"
USER2 = "usr_test_2"

TOKEN_FULL = "test_full_token"
TOKEN_READONLY = "test_readonly_token"
TOKEN_WS2 = "test_ws2_token"


def _inject_tokens():
    global _TOKEN_REGISTRY
    import approval_service.auth as auth_module

    auth_module._TOKEN_REGISTRY = {
        TOKEN_FULL: AuthContext(
            workspace_id=WS1,
            user_id=USER1,
            actions={"approval:read", "approval:create", "approval:decide", "approval:cancel"},
        ),
        TOKEN_READONLY: AuthContext(
            workspace_id=WS1,
            user_id=USER2,
            actions={"approval:read"},
        ),
        TOKEN_WS2: AuthContext(
            workspace_id=WS2,
            user_id=USER2,
            actions={"approval:read", "approval:create", "approval:decide", "approval:cancel"},
        ),
    }


_inject_tokens()


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN_FULL}"}


@pytest.fixture
def readonly_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN_READONLY}"}


@pytest.fixture
def ws2_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN_WS2}"}


# ---------------------------------------------------------------------------
# Common request body factories
# ---------------------------------------------------------------------------

def make_create_body(**overrides) -> dict:
    base = {
        "sourceType": "publication",
        "sourceId": "pub_123",
        "title": "Test approval",
        "description": "A test description",
        "reviewerUserIds": ["usr_rev_1", "usr_rev_2"],
    }
    base.update(overrides)
    return base
