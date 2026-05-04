"""MockSAPClient — customer/address/staging behavior."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from apps.artagent.backend.src.services.enbridge.sap.client_mock import MockSAPClient
from apps.artagent.backend.src.services.enbridge.sap.schema import (
    AddressSearchRequest,
    CustomerSearchRequest,
    MoveInStagingRequest,
)


@pytest.fixture
def client(frozen_today):
    return MockSAPClient(clock=lambda: frozen_today, deterministic=True)


# ── customer search ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_customer_exact_match_email(client):
    resp = await client.search_customer(
        CustomerSearchRequest(
            first_name="Aanya", last_name="Patel", email="aanya.patel@example.com"
        )
    )
    assert resp.match_quality == "exact"
    assert len(resp.matches) == 1
    assert resp.matches[0].bp_id == "BP10000001"


@pytest.mark.asyncio
async def test_customer_exact_match_phone_only(client):
    resp = await client.search_customer(
        CustomerSearchRequest(first_name="Hugh", last_name="Nguyen", phone="+14165551006")
    )
    assert resp.match_quality == "exact"
    assert resp.matches[0].bp_id == "BP10000006"


@pytest.mark.asyncio
async def test_customer_partial_with_typo(client):
    # "Lea" within Levenshtein 2 of "Lee"
    resp = await client.search_customer(
        CustomerSearchRequest(
            first_name="Marcus", last_name="Lea", email="marcus.l@example.com"
        )
    )
    assert resp.match_quality in ("exact", "partial")
    assert any(m.last_name == "Lee" for m in resp.matches)


@pytest.mark.asyncio
async def test_customer_partial_two_candidates(client):
    # "Priya Singh" exists twice in fixtures with different emails/phones
    resp = await client.search_customer(
        CustomerSearchRequest(first_name="Priya", last_name="Singh")
    )
    assert resp.match_quality == "partial"
    assert len(resp.matches) >= 2


@pytest.mark.asyncio
async def test_customer_none(client):
    resp = await client.search_customer(
        CustomerSearchRequest(first_name="Zzzzz", last_name="Qqqqqq")
    )
    assert resp.match_quality == "none"
    assert resp.matches == []


@pytest.mark.asyncio
async def test_customer_case_insensitive(client):
    resp = await client.search_customer(
        CustomerSearchRequest(
            first_name="aanya", last_name="PATEL", email="AANYA.PATEL@example.com"
        )
    )
    assert resp.match_quality == "exact"


# ── address drilldown ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_address_postal_only_returns_city(client):
    resp = await client.search_service_address(AddressSearchRequest(postal_code="M5V"))
    assert resp.next_drilldown == "city"
    assert len(resp.candidates) == 1
    assert resp.candidates[0].city == "Toronto"


@pytest.mark.asyncio
async def test_address_with_city_returns_streets(client):
    resp = await client.search_service_address(
        AddressSearchRequest(postal_code="M5V", city="Toronto")
    )
    assert resp.next_drilldown == "street"
    streets = {c.street for c in resp.candidates}
    assert streets == {"Front Street West", "King Street West"}


@pytest.mark.asyncio
async def test_address_with_street_returns_house_numbers(client):
    resp = await client.search_service_address(
        AddressSearchRequest(
            postal_code="M5V", city="Toronto", street="Front Street West"
        )
    )
    assert resp.next_drilldown == "house_number"
    houses = {c.house_number for c in resp.candidates}
    assert houses == {"100", "200"}


@pytest.mark.asyncio
async def test_address_full_drilldown_returns_units(client):
    resp = await client.search_service_address(
        AddressSearchRequest(
            postal_code="M5V",
            city="Toronto",
            street="Front Street West",
            house_number="100",
        )
    )
    assert resp.next_drilldown == "done"
    assert len(resp.candidates) == 2
    assert {c.unit for c in resp.candidates} == {"3201", "3202"}


@pytest.mark.asyncio
async def test_address_unknown_postal(client):
    resp = await client.search_service_address(AddressSearchRequest(postal_code="ZZZ"))
    assert resp.next_drilldown == "done"
    assert resp.candidates == []


@pytest.mark.asyncio
async def test_address_decommissioned_filtered(client):
    resp = await client.search_service_address(
        AddressSearchRequest(
            postal_code="L4B",
            city="Richmond Hill",
            street="Major Mackenzie Drive East",
            house_number="9000",
        )
    )
    assert resp.next_drilldown == "done"
    assert all(c.premise_status != "decommissioned" for c in resp.candidates)
    assert len(resp.candidates) == 1


# ── staging ─────────────────────────────────────────────────────────────────


def _payload(today: date, **overrides) -> MoveInStagingRequest:
    base = dict(
        conversation_id="conv_test_xxxxxxxx",
        bp_id="BP10000002",
        address_id="AD-M5V-FSW-100-3201",
        mi_date=today + timedelta(days=10),
        occupancy="tenant",
        contact_email="marcus@example.com",
        ebill_opt_in=True,
        captured_at=datetime.now(timezone.utc),
        captured_by_agent="EnbMoveIn@v0.1",
    )
    base.update(overrides)
    return MoveInStagingRequest(**base)


@pytest.mark.asyncio
async def test_staging_valid_returns_confirmation(client, frozen_today):
    resp = await client.post_movein_staging(_payload(frozen_today))
    assert resp.validation_status == "valid"
    assert resp.confirmation_number is not None
    assert resp.confirmation_number.startswith(f"MI-{frozen_today.year}-")


@pytest.mark.asyncio
async def test_staging_past_date_rejected(client, frozen_today):
    resp = await client.post_movein_staging(
        _payload(frozen_today, mi_date=frozen_today - timedelta(days=1))
    )
    assert resp.validation_status == "invalid"
    assert any("past" in e for e in resp.validation_errors)


@pytest.mark.asyncio
async def test_staging_too_far_future_rejected(client, frozen_today):
    resp = await client.post_movein_staging(
        _payload(frozen_today, mi_date=frozen_today + timedelta(days=120))
    )
    assert resp.validation_status == "invalid"
    assert any("90" in e for e in resp.validation_errors)


@pytest.mark.asyncio
async def test_staging_unknown_bp(client, frozen_today):
    resp = await client.post_movein_staging(
        _payload(frozen_today, bp_id="BP99999999")
    )
    assert resp.validation_status == "invalid"
    assert any("bp_id" in e for e in resp.validation_errors)


@pytest.mark.asyncio
async def test_staging_unknown_address(client, frozen_today):
    resp = await client.post_movein_staging(
        _payload(frozen_today, address_id="AD-XX-NOPE")
    )
    assert resp.validation_status == "invalid"
    assert any("address_id" in e for e in resp.validation_errors)
