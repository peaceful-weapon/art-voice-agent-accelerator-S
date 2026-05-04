"""Closed enum of Enbridge POC audit event types.

A new event type requires a code change + PR — keeps dashboards stable.
See plan §5.5.
"""

from __future__ import annotations

from enum import Enum


class AuditEventType(str, Enum):
    # Identity
    IDENTITY_VERIFIED = "identity.verified"
    IDENTITY_NOT_FOUND = "identity.not_found"
    # Routing
    HANDOFF_DISPATCHED = "handoff.dispatched"
    HANDOFF_RETURNED = "handoff.returned"
    # MoveIn
    ADDRESS_NARROWED = "address.narrowed"
    ADDRESS_NOT_FOUND = "address.not_found"
    SLOT_CAPTURED = "slot.captured"
    READBACK_COMPLETED = "movein.readback_completed"
    MOVEIN_SUBMITTING = "movein.submitting"
    MOVEIN_SUBMITTED = "movein.submitted"
    MOVEIN_REJECTED = "movein.rejected"
    # AddressChange (stub)
    MAILING_CAPTURED = "mailing_address.captured"
    # Ops
    ESCALATED = "escalated"
    CALL_ENDED = "call.ended"
    DISPOSITION_FAILED = "disposition_set_failed"


ALL_EVENT_TYPES: list[str] = [e.value for e in AuditEventType]
