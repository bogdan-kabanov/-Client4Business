"""Business logic layer — keeps routers thin."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from approval_service.events import (
    EventPublisher,
    approval_request_created_event,
    approval_request_decided_event,
)
from approval_service.models import ApprovalRequest, ApprovalStatus, AuditEntry
from approval_service.schemas import (
    ApprovalRequestListOut,
    ApprovalRequestOut,
    ApproveBody,
    CancelBody,
    CreateApprovalRequestBody,
    RejectBody,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FINAL_STATUSES = {ApprovalStatus.approved, ApprovalStatus.rejected, ApprovalStatus.cancelled}


def _pack_reviewer_ids(ids: list[str]) -> str:
    return ",".join(ids)


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------

async def create_approval_request(
    db: AsyncSession,
    publisher: EventPublisher,
    workspace_id: str,
    actor_id: str,
    body: CreateApprovalRequestBody,
) -> ApprovalRequestOut:
    """Create a new approval request, honouring idempotency."""

    # --- Idempotency check ---------------------------------------------------
    if body.idempotency_key:
        existing = await db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.workspace_id == workspace_id,
                ApprovalRequest.idempotency_key == body.idempotency_key,
            )
        )
        if existing:
            logger.info(
                "Idempotent duplicate detected",
                extra={"idempotency_key": body.idempotency_key, "request_id": existing.id},
            )
            return ApprovalRequestOut.from_orm_model(existing)

    request = ApprovalRequest(
        workspace_id=workspace_id,
        source_type=body.source_type,
        source_id=body.source_id,
        title=body.title,
        description=body.description,
        reviewer_user_ids=_pack_reviewer_ids(body.reviewer_user_ids),
        created_by=actor_id,
        idempotency_key=body.idempotency_key,
    )
    db.add(request)

    # Flush to get the generated id before creating the audit entry
    try:
        await db.flush()
    except IntegrityError:
        # Race condition: another request with the same idempotency key was
        # committed between our SELECT and INSERT.  Rollback and re-fetch.
        await db.rollback()
        existing = await db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.workspace_id == workspace_id,
                ApprovalRequest.idempotency_key == body.idempotency_key,
            )
        )
        if existing:
            return ApprovalRequestOut.from_orm_model(existing)
        raise  # unexpected error — re-raise

    audit = AuditEntry(
        request_id=request.id,
        action="created",
        actor_id=actor_id,
        comment=None,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(request)

    event = approval_request_created_event(
        request_id=request.id,
        workspace_id=workspace_id,
        source_type=request.source_type.value,
        source_id=request.source_id,
        created_by=actor_id,
    )
    await publisher.publish(event)

    return ApprovalRequestOut.from_orm_model(request)


async def list_approval_requests(
    db: AsyncSession,
    workspace_id: str,
    offset: int = 0,
    limit: int = 50,
) -> ApprovalRequestListOut:
    total: int = await db.scalar(
        select(func.count()).select_from(ApprovalRequest).where(
            ApprovalRequest.workspace_id == workspace_id
        )
    )  # type: ignore[assignment]

    rows = (
        await db.scalars(
            select(ApprovalRequest)
            .where(ApprovalRequest.workspace_id == workspace_id)
            .order_by(ApprovalRequest.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    return ApprovalRequestListOut(
        items=[ApprovalRequestOut.from_orm_model(r) for r in rows],
        total=total or 0,
    )


async def get_approval_request(
    db: AsyncSession,
    workspace_id: str,
    request_id: str,
) -> ApprovalRequestOut:
    request = await _get_or_404(db, workspace_id, request_id)
    return ApprovalRequestOut.from_orm_model(request)


async def approve_request(
    db: AsyncSession,
    publisher: EventPublisher,
    workspace_id: str,
    request_id: str,
    actor_id: str,
    body: ApproveBody,
) -> ApprovalRequestOut:
    request = await _get_or_404(db, workspace_id, request_id)
    _assert_not_final(request)

    request.status = ApprovalStatus.approved
    db.add(AuditEntry(
        request_id=request.id,
        action="approved",
        actor_id=actor_id,
        comment=body.comment,
    ))
    await db.commit()
    await db.refresh(request)

    await publisher.publish(
        approval_request_decided_event(request.id, workspace_id, "approved", actor_id)
    )
    return ApprovalRequestOut.from_orm_model(request)


async def reject_request(
    db: AsyncSession,
    publisher: EventPublisher,
    workspace_id: str,
    request_id: str,
    actor_id: str,
    body: RejectBody,
) -> ApprovalRequestOut:
    request = await _get_or_404(db, workspace_id, request_id)
    _assert_not_final(request)

    request.status = ApprovalStatus.rejected
    db.add(AuditEntry(
        request_id=request.id,
        action="rejected",
        actor_id=actor_id,
        comment=body.reason,
    ))
    await db.commit()
    await db.refresh(request)

    await publisher.publish(
        approval_request_decided_event(request.id, workspace_id, "rejected", actor_id)
    )
    return ApprovalRequestOut.from_orm_model(request)


async def cancel_request(
    db: AsyncSession,
    publisher: EventPublisher,
    workspace_id: str,
    request_id: str,
    actor_id: str,
    body: CancelBody,
) -> ApprovalRequestOut:
    request = await _get_or_404(db, workspace_id, request_id)
    _assert_not_final(request)

    request.status = ApprovalStatus.cancelled
    db.add(AuditEntry(
        request_id=request.id,
        action="cancelled",
        actor_id=actor_id,
        comment=body.reason,
    ))
    await db.commit()
    await db.refresh(request)

    await publisher.publish(
        approval_request_decided_event(request.id, workspace_id, "cancelled", actor_id)
    )
    return ApprovalRequestOut.from_orm_model(request)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

async def _get_or_404(
    db: AsyncSession, workspace_id: str, request_id: str
) -> ApprovalRequest:
    from fastapi import HTTPException, status

    request = await db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id,
            ApprovalRequest.workspace_id == workspace_id,
        )
    )
    if request is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Approval request '{request_id}' not found in workspace '{workspace_id}'",
        )
    return request


def _assert_not_final(request: ApprovalRequest) -> None:
    from fastapi import HTTPException, status

    if request.status in _FINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Request is already in a final state: {request.status.value}",
        )
