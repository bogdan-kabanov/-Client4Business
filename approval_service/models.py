"""SQLAlchemy ORM models."""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from approval_service.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class SourceType(str, enum.Enum):
    publication = "publication"
    scenario = "scenario"
    edit = "edit"
    external = "external"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    cancelled = "cancelled"


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    source_type: Mapped[SourceType] = mapped_column(Enum(SourceType), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), nullable=False, default=ApprovalStatus.pending
    )

    # External user ids — stored as comma-separated string (simple, no extra table needed)
    reviewer_user_ids: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Who created this request
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now, onupdate=_now
    )

    # Idempotency: clients may pass an idempotency key; duplicate requests with
    # the same key inside the same workspace are silently de-duplicated.
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    audit_entries: Mapped[list["AuditEntry"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        # Unique idempotency key per workspace (NULL values are not considered duplicate)
        UniqueConstraint("workspace_id", "idempotency_key", name="uq_workspace_idempotency"),
    )


class AuditEntry(Base):
    """Immutable audit log — one row per state change."""

    __tablename__ = "audit_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # The action that was performed
    action: Mapped[str] = mapped_column(String(64), nullable=False)

    # Who performed the action
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)

    # Optional human-readable comment / reason
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    request: Mapped["ApprovalRequest"] = relationship(back_populates="audit_entries")
