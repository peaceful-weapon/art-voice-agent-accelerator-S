"""
Enbridge SAP-facing tools.

Each tool:
  1. Validates ``args`` via the canonical Pydantic model in
     :mod:`src.services.enbridge.sap.schema` — invalid args → ``error``
     envelope, never reach the SAP backend.
  2. Calls into the env-toggled SAP client (mock for the POC).
  3. Returns a uniform ``{"success": …}`` envelope.

Schemas exposed to the model are produced by
:func:`src.services.enbridge.sap.strict_schema.to_strict_schema` so
``gpt-realtime`` accepts them with ``strict=True``.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationError

from apps.artagent.backend.registries.toolstore.enbridge.common import (
    envelope_err,
    envelope_err_sap,
    envelope_ok,
)
from apps.artagent.backend.registries.toolstore.registry import register_tool
from apps.artagent.backend.src.services.enbridge.sap.errors import SAPError
from apps.artagent.backend.src.services.enbridge.sap.factory import get_sap_client
from apps.artagent.backend.src.services.enbridge.sap.schema import (
    AddressSearchRequest,
    CustomerSearchRequest,
    MoveInStagingRequest,
)
from apps.artagent.backend.src.services.enbridge.sap.strict_schema import (
    to_strict_schema,
)


# ── search_customer ─────────────────────────────────────────────────────────


async def _exec_search_customer(args: dict[str, Any]) -> dict[str, Any]:
    try:
        req = CustomerSearchRequest.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    try:
        resp = await get_sap_client().search_customer(req)
    except SAPError as e:
        return envelope_err_sap(e)
    return envelope_ok(resp.model_dump(mode="json"))


register_tool(
    name="search_customer",
    schema={
        "name": "search_customer",
        "description": (
            "Look up an Enbridge customer by full name plus email OR phone (E.164). "
            "Returns up to 3 candidates with match_quality in {exact, partial, none}. "
            "If 'none', do NOT retry — escalate or politely end the call."
        ),
        "parameters": to_strict_schema(CustomerSearchRequest),
        "strict": True,
    },
    executor=_exec_search_customer,
    tags={"enbridge", "sap", "identity"},
)


# ── search_service_address ──────────────────────────────────────────────────


async def _exec_search_service_address(args: dict[str, Any]) -> dict[str, Any]:
    try:
        req = AddressSearchRequest.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    try:
        resp = await get_sap_client().search_service_address(req)
    except SAPError as e:
        return envelope_err_sap(e)
    return envelope_ok(resp.model_dump(mode="json"))


register_tool(
    name="search_service_address",
    schema={
        "name": "search_service_address",
        "description": (
            "Drill down from postal_code → city → street → house_number to lock in a "
            "service address. Returns candidate(s) and 'next_drilldown' telling you what "
            "field to ask the caller for next. When 'next_drilldown' is 'done' you have "
            "a usable address_id."
        ),
        "parameters": to_strict_schema(AddressSearchRequest),
        "strict": True,
    },
    executor=_exec_search_service_address,
    tags={"enbridge", "sap", "address"},
)


# ── validate_movein_payload (pure local dry-run) ────────────────────────────


async def _exec_validate_movein_payload(args: dict[str, Any]) -> dict[str, Any]:
    try:
        req = MoveInStagingRequest.model_validate(args)
    except ValidationError as e:
        return envelope_ok(
            {"validation_status": "invalid", "validation_errors": [str(e)]}
        )
    today = date.today()
    errors: list[str] = []
    if req.mi_date < today:
        errors.append(f"mi_date {req.mi_date.isoformat()} is in the past")
    elif (req.mi_date - today).days > 90:
        errors.append("mi_date is more than 90 days in the future")
    return envelope_ok(
        {
            "validation_status": "invalid" if errors else "valid",
            "validation_errors": errors,
        }
    )


register_tool(
    name="validate_movein_payload",
    schema={
        "name": "validate_movein_payload",
        "description": (
            "Pure local dry-run of submit_movein_staging. Use this BEFORE the read-back "
            "to catch invalid dates / missing fields without hitting SAP. Returns "
            "{validation_status, validation_errors}."
        ),
        "parameters": to_strict_schema(MoveInStagingRequest),
        "strict": True,
    },
    executor=_exec_validate_movein_payload,
    tags={"enbridge", "movein"},
)


# ── submit_movein_staging ───────────────────────────────────────────────────


async def _exec_submit_movein_staging(args: dict[str, Any]) -> dict[str, Any]:
    try:
        req = MoveInStagingRequest.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    try:
        resp = await get_sap_client().post_movein_staging(req)
    except SAPError as e:
        return envelope_err_sap(e)
    return envelope_ok(resp.model_dump(mode="json"))


register_tool(
    name="submit_movein_staging",
    schema={
        "name": "submit_movein_staging",
        "description": (
            "Submit the assembled Move-In payload to SAP CIS (ZEXTMIO2 staging). "
            "Returns {staging_doc_id, validation_status, validation_errors, "
            "confirmation_number}. CALL ONLY AFTER the caller has confirmed the "
            "read-back in this turn or the immediately prior turn."
        ),
        "parameters": to_strict_schema(MoveInStagingRequest),
        "strict": True,
    },
    executor=_exec_submit_movein_staging,
    tags={"enbridge", "sap", "movein"},
)


# ── read_back_summary (pure prose helper) ───────────────────────────────────


class _ReadBackSlots(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_first_name: str = Field(min_length=1)
    customer_last_name: str = Field(min_length=1)
    address_text: str = Field(min_length=3)
    mi_date: date
    occupancy: str = Field(pattern=r"^(owner|tenant)$")
    contact_email: EmailStr
    ebill_opt_in: bool


async def _exec_read_back_summary(args: dict[str, Any]) -> dict[str, Any]:
    try:
        s = _ReadBackSlots.model_validate(args)
    except ValidationError as e:
        return envelope_err("invalid_args", str(e))
    ebill = "paperless billing" if s.ebill_opt_in else "paper billing by mail"
    text = (
        f"Just to confirm: a move-in for {s.customer_first_name} "
        f"{s.customer_last_name} at {s.address_text}, starting "
        f"{s.mi_date.isoformat()}, as the {s.occupancy}. "
        f"We'll send confirmation to {s.contact_email} and you'd like {ebill}."
    )
    return envelope_ok({"prose": text, "captured_at": datetime.now(timezone.utc).isoformat()})


register_tool(
    name="read_back_summary",
    schema={
        "name": "read_back_summary",
        "description": (
            "Render a one-paragraph confirmation read-back for the caller. "
            "Always call this AFTER validate_movein_payload returns 'valid' "
            "and BEFORE submit_movein_staging."
        ),
        "parameters": to_strict_schema(_ReadBackSlots),
        "strict": True,
    },
    executor=_exec_read_back_summary,
    tags={"enbridge", "movein"},
)
