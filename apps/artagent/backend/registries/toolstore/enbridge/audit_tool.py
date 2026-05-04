"""
Enbridge audit-event tool.

Persists a single ``audit_events`` row.  The Realtime model is constrained
to the fixed enum from :mod:`src.services.enbridge.audit_events` so
dashboards never see a typo.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.artagent.backend.registries.toolstore.enbridge.common import (
    envelope_err,
    envelope_ok,
)
from apps.artagent.backend.registries.toolstore.registry import register_tool
from apps.artagent.backend.src.services.enbridge.audit_events import ALL_EVENT_TYPES
from apps.artagent.backend.src.services.enbridge.pii import sha256_hex
from apps.artagent.backend.src.services.enbridge.repositories import audit_append
from apps.artagent.backend.src.services.enbridge.sap.strict_schema import (
    to_strict_schema,
)


class _AuditArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str = Field(min_length=8)
    agent_name: str = Field(min_length=1, max_length=80)
    event_type: str = Field(pattern=r"^[a-z_]+\.[a-z_]+$")
    tool_name: str | None = None
    redacted_payload: dict[str, Any] | None = Field(default=None)
    success: bool | None = None


async def _exec_log_audit_event(args: dict[str, Any]) -> dict[str, Any]:
    try:
        a = _AuditArgs.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))

    if a.event_type not in ALL_EVENT_TYPES:
        return envelope_err(
            "unknown_event_type",
            f"event_type {a.event_type!r} not in vocabulary",
        )

    payload_hash = sha256_hex(a.redacted_payload) if a.redacted_payload else None
    try:
        doc = await audit_append(
            conversation_id=a.conversation_id,
            agent_name=a.agent_name,
            tool_name=a.tool_name,
            event_type=a.event_type,
            args_hash=payload_hash,
            result_summary=a.redacted_payload,
            success=a.success,
        )
    except Exception as e:  # pragma: no cover — Cosmos failure path
        return envelope_err("audit_persist_failed", str(e), retryable=True)

    return envelope_ok({"seq": doc.get("seq"), "id": doc.get("_id")})


register_tool(
    name="log_audit_event",
    schema={
        "name": "log_audit_event",
        "description": (
            "Append one audit event for the current conversation. NEVER pass raw "
            "PII (email, phone) — the redacted_payload should already be redacted "
            "via the PRD §5.4 rules. Use only event_type values from the closed vocabulary."
        ),
        "parameters": to_strict_schema(_AuditArgs),
        "strict": True,
    },
    executor=_exec_log_audit_event,
    tags={"enbridge", "audit"},
)
