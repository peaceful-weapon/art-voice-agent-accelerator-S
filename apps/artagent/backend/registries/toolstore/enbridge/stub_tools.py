"""
Enbridge stub tools — escalate_to_human, capture_new_mailing_address.

POC stubs; both succeed and write a log line.  The escalate path is what
Greeter uses when authentication fails or intent is unclear; the address
capture path is what the AddressChange stub persona uses.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.artagent.backend.registries.toolstore.enbridge.common import (
    envelope_err,
    envelope_ok,
)
from apps.artagent.backend.registries.toolstore.registry import register_tool
from apps.artagent.backend.src.services.enbridge.sap.strict_schema import (
    to_strict_schema,
)


class _EscalateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=200)
    urgency: Literal["low", "normal", "high"] = "normal"


async def _exec_escalate(args: dict[str, Any]) -> dict[str, Any]:
    try:
        a = _EscalateArgs.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    return envelope_ok(
        {
            "escalated": True,
            "reason": a.reason,
            "urgency": a.urgency,
            "next_action": "transfer_to_live_agent_queue",
        }
    )


register_tool(
    name="escalate_to_human",
    schema={
        "name": "escalate_to_human",
        "description": (
            "Escalate the call to a live human agent. Use when authentication "
            "fails, the caller is hostile or in distress, or the intent is "
            "outside the POC scope (move-in / address change)."
        ),
        "parameters": to_strict_schema(_EscalateArgs),
        "strict": True,
    },
    executor=_exec_escalate,
    tags={"enbridge", "escalation"},
)


class _MailingAddressArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bp_id: str = Field(pattern=r"^BP\d{8}$")
    line1: str = Field(min_length=2, max_length=120)
    line2: str | None = Field(default=None, max_length=120)
    city: str = Field(min_length=2, max_length=80)
    province: str = Field(pattern=r"^[A-Z]{2}$")
    postal_code: str = Field(pattern=r"^[A-Z]\d[A-Z] ?\d[A-Z]\d$")


async def _exec_capture_mailing(args: dict[str, Any]) -> dict[str, Any]:
    try:
        a = _MailingAddressArgs.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    return envelope_ok(
        {
            "captured": True,
            "bp_id": a.bp_id,
            "summary": f"{a.line1}, {a.city}, {a.province} {a.postal_code}",
        }
    )


register_tool(
    name="capture_new_mailing_address",
    schema={
        "name": "capture_new_mailing_address",
        "description": (
            "POC stub — capture a new mailing address for the BP. Does NOT submit "
            "to SAP (Phase-2). Returns a confirmation summary string."
        ),
        "parameters": to_strict_schema(_MailingAddressArgs),
        "strict": True,
    },
    executor=_exec_capture_mailing,
    tags={"enbridge", "address_change"},
)
