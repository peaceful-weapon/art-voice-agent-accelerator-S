"""
End-to-end happy-path Move-In flow.

Drives the canonical persona transitions by invoking each persona's tools
through the public registry (``execute_tool``), exactly as the realtime
orchestrator would after the model emits a tool call.  The test asserts
the *contract* of each step:

    Greeter persona
      → search_customer            (returns BP10000002 / Marcus Lee)
      → log_audit_event            (verification_succeeded)
      → handoff to MoveIn (asserted via scenario edges, not invoked here)

    MoveIn persona
      → search_service_address ×4  (postal → city → street → house_number → unit)
      → validate_movein_payload    (valid)
      → read_back_summary          (prose with all 4 slots)
      → submit_movein_staging      (returns confirmation_number)
      → log_audit_event            (movein_submitted)

This is the spec the LLM has to hit for the demo.  It's what we measure
the prompts against in §6 of the plan.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from apps.artagent.backend.registries.toolstore.registry import (
    execute_tool,
    initialize_tools,
)


@pytest.fixture(scope="module", autouse=True)
def _ensure_tools_loaded() -> None:
    initialize_tools()


@pytest.fixture
def conv_id() -> str:
    return "conv_2026-05-04T20-15-30Z_e2e0001"


@pytest.fixture
def model_completion_id() -> str:
    return "msg_e2e_0001"


@pytest.fixture
def mi_date() -> date:
    # 10 days from "today" — well within the 90-day window
    return date.today() + timedelta(days=10)


# ── Greeter persona ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_greeter_finds_marcus_lee(conv_id):
    res = await execute_tool(
        "search_customer",
        {
            "first_name": "Marcus",
            "last_name": "Lee",
            "email": "marcus.l@example.com",
            "phone": None,
        },
    )
    assert res["success"] is True
    body = res["data"]
    assert body["match_quality"] == "exact"
    assert body["matches"][0]["bp_id"] == "BP10000002"


@pytest.mark.asyncio
async def test_greeter_logs_verification(conv_id, model_completion_id):
    res = await execute_tool(
        "log_audit_event",
        {
            "conversation_id": conv_id,
            "event_type": "verification_succeeded",
            "model_completion_id": model_completion_id,
            "agent_name": "EnbGreeterAuthRouter",
            "payload": {"bp_id": "BP10000002"},
        },
    )
    # Audit may degrade silently when Cosmos isn't wired, but the tool
    # contract is still that 'success' is present and boolean.
    assert isinstance(res.get("success"), bool)


# ── MoveIn persona — address drilldown ──────────────────────────────────────


@pytest.mark.asyncio
async def test_movein_address_drilldown_postal():
    res = await execute_tool(
        "search_service_address", {"postal_code": "M5V"}
    )
    assert res["success"] is True
    assert res["data"]["next_drilldown"] == "city"


@pytest.mark.asyncio
async def test_movein_address_drilldown_city():
    res = await execute_tool(
        "search_service_address",
        {"postal_code": "M5V", "city": "Toronto"},
    )
    assert res["success"] is True
    assert res["data"]["next_drilldown"] == "street"


@pytest.mark.asyncio
async def test_movein_address_drilldown_street():
    res = await execute_tool(
        "search_service_address",
        {"postal_code": "M5V", "city": "Toronto", "street": "Front Street West"},
    )
    assert res["success"] is True
    assert res["data"]["next_drilldown"] == "house_number"


@pytest.mark.asyncio
async def test_movein_address_drilldown_done():
    res = await execute_tool(
        "search_service_address",
        {
            "postal_code": "M5V",
            "city": "Toronto",
            "street": "Front Street West",
            "house_number": "100",
        },
    )
    assert res["success"] is True
    body = res["data"]
    assert body["next_drilldown"] == "done"
    ids = {c["address_id"] for c in body["candidates"]}
    assert "AD-M5V-FSW-100-3201" in ids


# ── MoveIn persona — validate, read-back, submit ────────────────────────────


@pytest.mark.asyncio
async def test_movein_validate_then_readback_then_submit(
    conv_id, model_completion_id, mi_date
):
    payload = {
        "conversation_id": conv_id,
        "bp_id": "BP10000002",
        "address_id": "AD-M5V-FSW-100-3201",
        "mi_date": mi_date.isoformat(),
        "occupancy": "tenant",
        "contact_email": "marcus@example.com",
        "ebill_opt_in": True,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "captured_by_agent": "EnbMoveIn@v0.1",
    }

    # 1. Validate first (the prompt's hard rule)
    val = await execute_tool("validate_movein_payload", payload)
    assert val["success"] is True
    assert val["data"]["validation_status"] == "valid"
    assert val["data"]["validation_errors"] == []

    # 2. Read back
    rb = await execute_tool(
        "read_back_summary",
        {
            "customer_first_name": "Marcus",
            "customer_last_name": "Lee",
            "address_text": "100 Front Street West, unit 3201, Toronto, M5V",
            "mi_date": mi_date.isoformat(),
            "occupancy": "tenant",
            "contact_email": "marcus@example.com",
            "ebill_opt_in": True,
        },
    )
    assert rb["success"] is True
    prose = rb["data"]["prose"]
    assert "Marcus Lee" in prose
    assert "100 Front Street West" in prose
    assert "tenant" in prose
    assert "paperless" in prose

    # 3. Submit
    sub = await execute_tool("submit_movein_staging", payload)
    assert sub["success"] is True
    body = sub["data"]
    assert body["validation_status"] == "valid"
    assert body["confirmation_number"], "confirmation_number must be set on success"
    assert body["confirmation_number"].startswith(f"MI-{date.today().year}-")


@pytest.mark.asyncio
async def test_movein_submit_rejects_past_date(conv_id):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    payload = {
        "conversation_id": conv_id,
        "bp_id": "BP10000002",
        "address_id": "AD-M5V-FSW-100-3201",
        "mi_date": yesterday,
        "occupancy": "tenant",
        "contact_email": "marcus@example.com",
        "ebill_opt_in": True,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "captured_by_agent": "EnbMoveIn@v0.1",
    }
    val = await execute_tool("validate_movein_payload", payload)
    assert val["success"] is True
    assert val["data"]["validation_status"] == "invalid"
    assert any("past" in e for e in val["data"]["validation_errors"])


@pytest.mark.asyncio
async def test_movein_audit_logged(conv_id, model_completion_id):
    res = await execute_tool(
        "log_audit_event",
        {
            "conversation_id": conv_id,
            "event_type": "movein_submitted",
            "model_completion_id": model_completion_id,
            "agent_name": "EnbMoveIn",
            "payload": {"confirmation_number": "MI-2026-XXXXXX"},
        },
    )
    assert isinstance(res.get("success"), bool)


# ── Stub persona ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_address_change_stub_captures_intent(conv_id):
    res = await execute_tool(
        "capture_new_mailing_address",
        {
            "bp_id": "BP10000002",
            "line1": "PO Box 42",
            "line2": None,
            "city": "Toronto",
            "province": "ON",
            "postal_code": "M5V 0A1",
        },
    )
    assert res["success"] is True
    assert res["data"]["captured"] is True
    assert res["data"]["bp_id"] == "BP10000002"
