"""Approval-requests router."""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from approval_service import service
from approval_service.auth import (
    ACTION_CANCEL,
    ACTION_CREATE,
    ACTION_DECIDE,
    ACTION_READ,
    AuthContext,
    get_auth_context,
)
from approval_service.database import get_db
from approval_service.events import EventPublisher, get_publisher
from approval_service.schemas import (
    ApprovalRequestListOut,
    ApprovalRequestOut,
    ApproveBody,
    CancelBody,
    CreateApprovalRequestBody,
    RejectBody,
)

router = APIRouter(
    prefix="/api/v1/workspaces/{workspace_id}/approval-requests",
    tags=["approval-requests"],
)

# Type aliases for cleaner signatures
_WorkspaceId = Annotated[str, Path(min_length=1, max_length=255)]
_RequestId = Annotated[str, Path(min_length=1, max_length=255)]
_Auth = Annotated[AuthContext, Depends(get_auth_context)]
_DB = Annotated[AsyncSession, Depends(get_db)]
_Publisher = Annotated[EventPublisher, Depends(get_publisher)]


def _check_workspace(ctx: AuthContext, workspace_id: str) -> None:
    """Ensure the token's workspace matches the URL workspace."""
    from fastapi import HTTPException

    if ctx.workspace_id != workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to this workspace is not permitted",
        )


def _json(model: ApprovalRequestOut | ApprovalRequestListOut, status_code: int = 200) -> JSONResponse:
    """Serialize with camelCase aliases."""
    return JSONResponse(
        content=model.model_dump(mode="json", by_alias=True),
        status_code=status_code,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("", status_code=status.HTTP_201_CREATED, summary="Create an approval request")
async def create_approval_request(
    workspace_id: _WorkspaceId,
    body: CreateApprovalRequestBody,
    auth: _Auth,
    db: _DB,
    publisher: _Publisher,
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_CREATE)
    result = await service.create_approval_request(
        db=db,
        publisher=publisher,
        workspace_id=workspace_id,
        actor_id=auth.user_id,
        body=body,
    )
    return _json(result, status_code=201)


@router.get("", summary="List approval requests in a workspace")
async def list_approval_requests(
    workspace_id: _WorkspaceId,
    auth: _Auth,
    db: _DB,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_READ)
    result = await service.list_approval_requests(
        db=db,
        workspace_id=workspace_id,
        offset=offset,
        limit=limit,
    )
    return _json(result)


@router.get("/{request_id}", summary="Get a single approval request")
async def get_approval_request(
    workspace_id: _WorkspaceId,
    request_id: _RequestId,
    auth: _Auth,
    db: _DB,
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_READ)
    result = await service.get_approval_request(
        db=db,
        workspace_id=workspace_id,
        request_id=request_id,
    )
    return _json(result)


@router.post("/{request_id}/approve", summary="Approve an approval request")
async def approve_request(
    workspace_id: _WorkspaceId,
    request_id: _RequestId,
    body: ApproveBody,
    auth: _Auth,
    db: _DB,
    publisher: _Publisher,
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_DECIDE)
    result = await service.approve_request(
        db=db,
        publisher=publisher,
        workspace_id=workspace_id,
        request_id=request_id,
        actor_id=auth.user_id,
        body=body,
    )
    return _json(result)


@router.post("/{request_id}/reject", summary="Reject an approval request")
async def reject_request(
    workspace_id: _WorkspaceId,
    request_id: _RequestId,
    body: RejectBody,
    auth: _Auth,
    db: _DB,
    publisher: _Publisher,
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_DECIDE)
    result = await service.reject_request(
        db=db,
        publisher=publisher,
        workspace_id=workspace_id,
        request_id=request_id,
        actor_id=auth.user_id,
        body=body,
    )
    return _json(result)


@router.post("/{request_id}/cancel", summary="Cancel an approval request")
async def cancel_request(
    workspace_id: _WorkspaceId,
    request_id: _RequestId,
    body: CancelBody,
    auth: _Auth,
    db: _DB,
    publisher: _Publisher,
) -> JSONResponse:
    _check_workspace(auth, workspace_id)
    auth.require(ACTION_CANCEL)
    result = await service.cancel_request(
        db=db,
        publisher=publisher,
        workspace_id=workspace_id,
        request_id=request_id,
        actor_id=auth.user_id,
        body=body,
    )
    return _json(result)
