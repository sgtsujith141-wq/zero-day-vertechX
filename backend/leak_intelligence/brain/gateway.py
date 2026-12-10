"""Secure event ingestion gateway with provenance enforcement and replay protection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from backend.schemas.canonical import canonical_sha256

from .events import (
    CallerContext,
    EventCategory,
    ProvenanceStatus,
    SecurityEvent,
    utc_now_iso,
)


class EventGatewayError(ValueError):
    """Base structured error for event gateway rejections."""


class UnauthorizedSourceError(EventGatewayError):
    """Raised when caller context is not authorized for the event category or provenance."""


class EventConflictError(EventGatewayError):
    """Raised when an existing event_id is reused with conflicting payload/attributes."""


class QueueBackpressureError(EventGatewayError):
    """Raised when the pending queue exceeds configured capacity."""


class EventFloodError(EventGatewayError):
    """Raised when per-exam event rate/count exceeds configured limit."""


EXTERNAL_ALLOWED_CATEGORIES: frozenset[EventCategory] = frozenset({
    EventCategory.SUSPECTED_LEAK_RECEIVED,
    EventCategory.PUBLIC_LEAK_REPORTED,
    EventCategory.ANONYMOUS_TIP_RECEIVED,
})

INTERNAL_ONLY_CATEGORIES: frozenset[EventCategory] = frozenset(EventCategory) - EXTERNAL_ALLOWED_CATEGORIES


@dataclass(frozen=True)
class GatewayConfig:
    max_payload_bytes: int = 65_536
    max_queue_depth: int = 500
    max_events_per_exam: int = 1000


@dataclass(frozen=True)
class GatewayResult:
    status: str  # "accepted" | "replayed"
    event: SecurityEvent
    content_sha256: str


class EventGateway:
    """Validates, authenticates provenance, deduplicates, and rate-limits events."""

    def __init__(self, config: GatewayConfig | None = None) -> None:
        self.config = config or GatewayConfig()
        self._seen_by_id: dict[str, str] = {}
        self._seen_by_source: dict[tuple[str, str], str] = {}
        self._exam_counts: dict[str, int] = {}

    def ingest(
        self,
        raw_event: dict[str, Any],
        caller: CallerContext,
        *,
        current_queue_depth: int = 0,
    ) -> GatewayResult:
        if current_queue_depth >= self.config.max_queue_depth:
            raise QueueBackpressureError(
                f"Processing queue full ({current_queue_depth} >= {self.config.max_queue_depth})."
            )

        if not isinstance(raw_event, dict):
            raise EventGatewayError("Event must be a JSON object.")

        # Never trust payload-supplied provenance or receipt timestamp
        sanitized = dict(raw_event)
        claimed_prov = sanitized.pop("provenance", None)
        sanitized.pop("received_at", None)

        if claimed_prov == ProvenanceStatus.VERIFIED_INTERNAL.value and (
            not caller.authenticated or caller.provenance != ProvenanceStatus.VERIFIED_INTERNAL
        ):
            raise UnauthorizedSourceError(
                "Caller attempted to claim verified_internal provenance without authenticated internal context."
            )

        try:
            cat = EventCategory(sanitized.get("category"))
        except ValueError as exc:
            raise EventGatewayError(f"Unsupported event category: {sanitized.get('category')!r}") from exc

        if cat not in caller.allowed_categories:
            raise UnauthorizedSourceError(
                f"Caller {caller.caller_id} is not authorized to emit {cat.value}."
            )
        if cat in INTERNAL_ONLY_CATEGORIES and caller.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL:
            raise UnauthorizedSourceError(
                f"External caller cannot emit internal security category {cat.value}."
            )

        # Enforce payload size before constructing model
        payload_obj = sanitized.get("payload") or {}
        if len(canonical_sha256(payload_obj).encode("utf-8")) > self.config.max_payload_bytes:
            raise EventGatewayError("Payload hash check failed.")
        import json
        encoded_payload = json.dumps(payload_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if len(encoded_payload) > self.config.max_payload_bytes:
            raise EventGatewayError(
                f"Event payload exceeds max_payload_bytes ({len(encoded_payload)} > {self.config.max_payload_bytes})."
            )

        sanitized["provenance"] = caller.provenance
        sanitized["received_at"] = utc_now_iso()

        # Anonymous tips cannot establish verified disclosure timing
        if caller.provenance == ProvenanceStatus.UNVERIFIED_EXTERNAL and "observed_at" in sanitized:
            # Keep as claimed time inside payload note, never as verified observed_at
            payload_copy = dict(payload_obj)
            payload_copy["claimed_observed_at"] = sanitized.pop("observed_at")
            sanitized["payload"] = payload_copy

        try:
            event = SecurityEvent.model_validate(sanitized)
        except ValidationError as exc:
            raise EventGatewayError(f"Malformed security event: {exc.errors()[0]['msg']}") from exc

        content_hash = canonical_sha256(
            event.model_dump(mode="json", exclude={"received_at"})
        )

        # Conflict & replay detection
        existing_hash = self._seen_by_id.get(event.event_id)
        if existing_hash is not None:
            if existing_hash != content_hash:
                raise EventConflictError(
                    f"Conflicting reuse of event_id {event.event_id!r} with different content."
                )
            return GatewayResult(status="replayed", event=event, content_sha256=content_hash)

        src_key = (event.source_component, event.source_event_id)
        if src_key in self._seen_by_source:
            if self._seen_by_source[src_key] != content_hash:
                raise EventConflictError(
                    f"Conflicting reuse of source_event_id {src_key} with different content."
                )
            return GatewayResult(status="replayed", event=event, content_sha256=content_hash)

        exam_cnt = self._exam_counts.get(event.exam_id, 0)
        if exam_cnt >= self.config.max_events_per_exam:
            raise EventFloodError(
                f"Exam {event.exam_id} exceeded max_events_per_exam ({self.config.max_events_per_exam})."
            )

        self._seen_by_id[event.event_id] = content_hash
        self._seen_by_source[src_key] = content_hash
        self._exam_counts[event.exam_id] = exam_cnt + 1
        return GatewayResult(status="accepted", event=event, content_sha256=content_hash)
