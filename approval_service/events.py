"""Event publishing abstraction.

The service is designed to emit domain events on every significant state change.
Currently two backends are supported:
  - "log"  — events are written to the structured logger (default, works without
              any infrastructure).
  - "noop" — events are silently discarded (useful in tests).

To integrate with a real message broker (Kafka, RabbitMQ, SNS/SQS, etc.) add a
new backend class that implements ``EventPublisher`` and wire it in
``get_publisher()``.

Security note: event payloads MUST NOT contain secrets, tokens, emails, storage
keys, signed URLs, provider URLs or raw provider payloads.  The schemas defined
here follow that rule — only opaque identifiers and safe metadata are included.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from approval_service.config import get_settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain event definitions
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def approval_request_created_event(
    request_id: str,
    workspace_id: str,
    source_type: str,
    source_id: str,
    created_by: str,
) -> dict[str, Any]:
    return {
        "event": "approval_request.created",
        "occurred_at": _now_iso(),
        "data": {
            "request_id": request_id,
            "workspace_id": workspace_id,
            "source_type": source_type,
            "source_id": source_id,
            "created_by": created_by,
        },
    }


def approval_request_decided_event(
    request_id: str,
    workspace_id: str,
    decision: str,  # "approved" | "rejected" | "cancelled"
    actor_id: str,
) -> dict[str, Any]:
    return {
        "event": f"approval_request.{decision}",
        "occurred_at": _now_iso(),
        "data": {
            "request_id": request_id,
            "workspace_id": workspace_id,
            "decision": decision,
            "actor_id": actor_id,
        },
    }


# ---------------------------------------------------------------------------
# Publisher interface + implementations
# ---------------------------------------------------------------------------

class EventPublisher(ABC):
    @abstractmethod
    async def publish(self, event: dict[str, Any]) -> None: ...


class LogEventPublisher(EventPublisher):
    """Writes events as structured log lines at INFO level."""

    async def publish(self, event: dict[str, Any]) -> None:
        logger.info("domain_event", extra={"event_payload": event})


class NoopEventPublisher(EventPublisher):
    async def publish(self, event: dict[str, Any]) -> None:
        pass  # intentionally silent


# ---------------------------------------------------------------------------
# Factory / dependency
# ---------------------------------------------------------------------------

_publisher: EventPublisher | None = None


def get_publisher() -> EventPublisher:
    global _publisher
    if _publisher is None:
        backend = get_settings().EVENTS_BACKEND
        if backend == "log":
            _publisher = LogEventPublisher()
        else:
            _publisher = NoopEventPublisher()
    return _publisher
