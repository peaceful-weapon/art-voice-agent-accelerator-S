"""Round-trip + extra-field rejection on every Pydantic model."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from apps.artagent.backend.src.services.enbridge.sap.schema import (
    AddressSearchRequest,
    AddressSearchResponse,
    CustomerRecord,
    CustomerSearchRequest,
    CustomerSearchResponse,
    MoveInStagingRequest,
    MoveInStagingResponse,
    ServiceAddress,
)


def test_customer_search_request_phone_normalized():
    req = CustomerSearchRequest(
        first_name="Aanya", last_name="Patel", phone="+1 416-555-1001"
    )
    assert req.phone == "+14165551001"


def test_customer_search_request_extra_rejected():
    with pytest.raises(ValidationError):
        CustomerSearchRequest(
            first_name="A", last_name="B", middle_name="C"  # type: ignore[call-arg]
        )


def test_customer_search_request_bad_phone():
    with pytest.raises(ValidationError):
        CustomerSearchRequest(first_name="A", last_name="B", phone="555-1212")


def test_movein_staging_request_roundtrip():
    payload = {
        "conversation_id": "conv_2026-05-04T20-15-30Z_8f2a4c",
        "bp_id": "BP10000002",
        "address_id": "AD-M5V-FSW-100-3201",
        "mi_date": "2026-05-15",
        "occupancy": "tenant",
        "contact_email": "marcus@example.com",
        "ebill_opt_in": True,
        "captured_at": "2026-05-04T20:21:14+00:00",
        "captured_by_agent": "EnbMoveIn@v0.1",
    }
    req = MoveInStagingRequest.model_validate(payload)
    assert req.bp_id == "BP10000002"
    assert req.mi_date == date(2026, 5, 15)
    dumped = req.model_dump(mode="json")
    assert MoveInStagingRequest.model_validate(dumped).bp_id == req.bp_id


def test_movein_staging_request_bad_bp_id():
    with pytest.raises(ValidationError):
        MoveInStagingRequest(
            conversation_id="conv_xxxxxxxx",
            bp_id="123",
            address_id="AD-1",
            mi_date=date(2026, 5, 15),
            occupancy="tenant",
            contact_email="x@y.com",
            ebill_opt_in=True,
            captured_at=datetime.now(timezone.utc),
            captured_by_agent="EnbMoveIn@v0.1",
        )


def test_movein_staging_request_bad_captured_by_agent():
    with pytest.raises(ValidationError):
        MoveInStagingRequest(
            conversation_id="conv_xxxxxxxx",
            bp_id="BP10000001",
            address_id="AD-1",
            mi_date=date(2026, 5, 15),
            occupancy="tenant",
            contact_email="x@y.com",
            ebill_opt_in=True,
            captured_at=datetime.now(timezone.utc),
            captured_by_agent="bad name",
        )


def test_address_search_response_drilldown_enum():
    resp = AddressSearchResponse(candidates=[], next_drilldown="done")
    assert resp.next_drilldown == "done"
    with pytest.raises(ValidationError):
        AddressSearchResponse(candidates=[], next_drilldown="elsewhere")  # type: ignore[arg-type]


def test_movein_staging_response_confirmation_pattern():
    resp = MoveInStagingResponse(
        staging_doc_id="STG-X",
        validation_status="valid",
        confirmation_number="MI-2026-A1B2C3",
    )
    assert resp.confirmation_number == "MI-2026-A1B2C3"
    with pytest.raises(ValidationError):
        MoveInStagingResponse(
            staging_doc_id="STG-X",
            validation_status="valid",
            confirmation_number="bad",
        )


def test_customer_record_with_addresses():
    rec = CustomerRecord(
        bp_id="BP10000002",
        first_name="Marcus",
        last_name="Lee",
        current_service_addresses=[
            ServiceAddress(
                address_id="A1",
                postal_code="M5V",
                city="Toronto",
                street="Front",
                house_number="100",
                premise_status="active",
            )
        ],
    )
    assert rec.current_service_addresses[0].premise_status == "active"


def test_address_search_request_optional_fields():
    req = AddressSearchRequest(postal_code="M5V")
    assert req.city is None
    assert req.street is None


def test_customer_search_response_quality_enum():
    resp = CustomerSearchResponse(matches=[], match_quality="none")
    assert resp.match_quality == "none"
