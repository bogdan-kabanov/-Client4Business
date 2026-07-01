"""Auth stub for local development.

Token format (Bearer header):
    <token>

Token registry (AUTH_TOKENS env var), comma-separated entries:
    <token>:<workspace_id>:<user_id>:<action1>+<action2>+...

Example:
    devtoken:ws_1:usr_1:approval:read+approval:create+approval:decide+approval:cancel

In a real deployment this would be replaced by JWT validation or an introspection
call to an identity service. No secrets are logged or returned to callers.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import Depends, Header, HTTPException, status

from approval_service.config import get_settings

# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

ACTION_READ = "approval:read"
ACTION_CREATE = "approval:create"
ACTION_DECIDE = "approval:decide"
ACTION_CANCEL = "approval:cancel"


@dataclass
class AuthContext:
    workspace_id: str
    user_id: str
    actions: set[str] = field(default_factory=set)

    def require(self, action: str) -> None:
        if action not in self.actions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {action}",
            )


# ---------------------------------------------------------------------------
# Token registry (built once at startup)
# ---------------------------------------------------------------------------

def _build_registry() -> dict[str, AuthContext]:
    settings = get_settings()
    registry: dict[str, AuthContext] = {}
    for entry in settings.AUTH_TOKENS.split(","):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":")
        # parts: [token, workspace_id, user_id, action1, action2, ...]
        # actions use ":" separator themselves so re-join from index 3
        if len(parts) < 4:
            continue
        token = parts[0]
        workspace_id = parts[1]
        user_id = parts[2]
        # remaining parts form colon-prefixed action fragments split by "+"
        raw_actions = ":".join(parts[3:])
        actions = set(raw_actions.split("+"))
        registry[token] = AuthContext(
            workspace_id=workspace_id,
            user_id=user_id,
            actions=actions,
        )
    return registry


_TOKEN_REGISTRY: dict[str, AuthContext] | None = None


def _get_registry() -> dict[str, AuthContext]:
    global _TOKEN_REGISTRY
    if _TOKEN_REGISTRY is None:
        _TOKEN_REGISTRY = _build_registry()
    return _TOKEN_REGISTRY


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

def get_auth_context(
    authorization: str | None = Header(default=None),
) -> AuthContext:
    """Extract and validate the Bearer token; return an AuthContext."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format. Expected: Bearer <token>",
            headers={"WWW-Authenticate": "Bearer"},
        )

    registry = _get_registry()
    ctx = registry.get(token)
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or unknown token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return ctx


AuthContextDep = Depends(get_auth_context)
