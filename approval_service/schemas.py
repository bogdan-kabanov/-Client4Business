"""Pydantic request / response schemas.

No secrets, tokens, emails, storage keys, signed URLs, provider URLs or raw
provider payloads are ever exposed in these schemas.
"""
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from approval_service.models import ApprovalStatus, SourceType


class _CamelModel(BaseModel):
    """Base model that accepts and serialises camelCase field names."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,  # also accept snake_case internally
        from_attributes=True,
    )


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------


class CreateApprovalRequestBody(_CamelModel):
    source_type: SourceType
    source_id: Annotated[str, Field(min_length=1, max_length=255)]
    title: Annotated[str, Field(min_length=1, max_length=512)]
    description: str | None = None
    reviewer_user_ids: Annotated[list[str], Field(min_length=1)]
    # Optional idempotency key supplied by the client.
    idempotency_key: str | None = Field(default=None, max_length=255)

    @field_validator("reviewer_user_ids")
    @classmethod
    def reviewer_ids_not_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("reviewer_user_ids must contain at least one user id")
        for uid in v:
            if not uid.strip():
                raise ValueError("reviewer user ids must not be blank")
        return v


class ApproveBody(_CamelModel):
    comment: str | None = Field(default=None, max_length=2048)


class RejectBody(_CamelModel):
    reason: Annotated[str, Field(min_length=1, max_length=2048)]


class CancelBody(_CamelModel):
    reason: Annotated[str, Field(min_length=1, max_length=2048)]


# ---------------------------------------------------------------------------
# Response bodies
# ---------------------------------------------------------------------------


class AuditEntryOut(_CamelModel):
    id: str
    action: str
    actor_id: str
    comment: str | None
    created_at: datetime


class ApprovalRequestOut(_CamelModel):
    id: str
    workspace_id: str
    source_type: SourceType
    source_id: str
    title: str
    description: str | None
    status: ApprovalStatus
    reviewer_user_ids: list[str]
    created_by: str
    created_at: datetime
    updated_at: datetime
    audit_entries: list[AuditEntryOut] = []

    @classmethod
    def from_orm_model(cls, obj: object) -> "ApprovalRequestOut":
        from approval_service.models import ApprovalRequest  # avoid circular

        m: ApprovalRequest = obj  # type: ignore[assignment]
        reviewer_ids = [r for r in m.reviewer_user_ids.split(",") if r] if m.reviewer_user_ids else []
        return cls(
            id=m.id,
            workspace_id=m.workspace_id,
            source_type=m.source_type,
            source_id=m.source_id,
            title=m.title,
            description=m.description,
            status=m.status,
            reviewer_user_ids=reviewer_ids,
            created_by=m.created_by,
            created_at=m.created_at,
            updated_at=m.updated_at,
            audit_entries=[
                AuditEntryOut.model_validate(e) for e in (m.audit_entries or [])
            ],
        )


class ApprovalRequestListOut(_CamelModel):
    items: list[ApprovalRequestOut]
    total: int
