"""
In-memory mock SAP client.

Loads fixtures lazily on first instantiation; subsequent searches are pure
dict lookups so we never block the WS hot path.

Behavior matrix lives in :func:`search_customer` / :func:`search_service_address`
/ :func:`post_movein_staging`.  See the f26189e7 plan §4.3 for the full spec.
"""

from __future__ import annotations

import json
import os
import secrets
import uuid
from datetime import date
from importlib import resources
from typing import Any, Callable

try:
    from rapidfuzz.distance import Levenshtein  # type: ignore
except ImportError:  # pragma: no cover — fall back to stdlib
    import difflib

    class _LevShim:
        @staticmethod
        def distance(a: str, b: str) -> int:
            # difflib.ratio gives similarity; convert to a cheap edit-distance
            # approximation good enough for "≤2".
            ratio = difflib.SequenceMatcher(a=a, b=b).ratio()
            return int(round((1 - ratio) * max(len(a), len(b))))

    Levenshtein = _LevShim  # type: ignore[assignment]

from .client_base import SAPClient
from .schema import (
    AddressSearchRequest,
    AddressSearchResponse,
    CustomerRecord,
    CustomerSearchRequest,
    CustomerSearchResponse,
    MoveInStagingRequest,
    MoveInStagingResponse,
    ServiceAddress,
)


def _name_match(a: str, b: str) -> bool:
    return Levenshtein.distance(a.lower(), b.lower()) <= 2


def _today_default() -> date:
    return date.today()


class MockSAPClient(SAPClient):
    """Fixture-backed SAP CIS replica for the POC."""

    def __init__(
        self,
        *,
        clock: Callable[[], date] = _today_default,
        deterministic: bool | None = None,
    ) -> None:
        self._clock = clock
        # SAP_DETERMINISTIC=1 makes confirmation numbers reproducible for demos.
        env_det = os.getenv("SAP_DETERMINISTIC", "0") == "1"
        self._deterministic = env_det if deterministic is None else deterministic
        self._customers: list[dict[str, Any]] = self._load_json("customers.json")
        self._addresses: dict[str, Any] = self._load_json("addresses.json")
        self._submitted: dict[str, dict[str, Any]] = {}
        self._det_counter = 0

    # ── Loading ──────────────────────────────────────────────────────────

    @staticmethod
    def _load_json(name: str) -> Any:
        pkg = "apps.artagent.backend.src.services.enbridge.sap.fixtures"
        with resources.files(pkg).joinpath(name).open("r", encoding="utf-8") as f:
            return json.load(f)

    # ── Customer search ──────────────────────────────────────────────────

    async def search_customer(
        self, req: CustomerSearchRequest
    ) -> CustomerSearchResponse:
        name_hits = [
            c
            for c in self._customers
            if _name_match(c["first_name"], req.first_name)
            and _name_match(c["last_name"], req.last_name)
        ]
        if not name_hits:
            return CustomerSearchResponse(matches=[], match_quality="none")

        email_hits = [
            c
            for c in name_hits
            if req.email and (c.get("email") or "").lower() == req.email.lower()
        ]
        phone_hits = [
            c for c in name_hits if req.phone and c.get("phone") == req.phone
        ]

        # exact: email matches AND (no phone supplied OR phone matches the same record)
        if email_hits and (
            req.phone is None or req.phone == email_hits[0].get("phone")
        ):
            return CustomerSearchResponse(
                matches=[CustomerRecord(**email_hits[0])], match_quality="exact"
            )
        # exact: phone matches AND no email supplied
        if phone_hits and req.email is None:
            return CustomerSearchResponse(
                matches=[CustomerRecord(**phone_hits[0])], match_quality="exact"
            )

        chosen = (email_hits or phone_hits or name_hits)[:3]
        return CustomerSearchResponse(
            matches=[CustomerRecord(**c) for c in chosen],
            match_quality="partial",
        )

    # ── Address drilldown ───────────────────────────────────────────────

    async def search_service_address(
        self, req: AddressSearchRequest
    ) -> AddressSearchResponse:
        node = self._addresses.get(req.postal_code.upper().replace(" ", ""))
        if node is None:
            return AddressSearchResponse(candidates=[], next_drilldown="done")

        city = node["city"]
        # Step 1: postal_code only → return one entry per known city
        if not req.city:
            sample_street = next(iter(node["streets"].keys()))
            sample_house = next(iter(node["streets"][sample_street].keys()))
            sample_unit_block = node["streets"][sample_street][sample_house][0]
            return AddressSearchResponse(
                candidates=[
                    ServiceAddress(
                        address_id=sample_unit_block["address_id"],
                        postal_code=req.postal_code,
                        city=city,
                        street=sample_street,
                        house_number=sample_house,
                        unit=sample_unit_block.get("unit"),
                        premise_status=sample_unit_block["premise_status"],
                    )
                ],
                next_drilldown="city",
            )

        # Step 2: + city → one entry per street
        if not req.street:
            cands: list[ServiceAddress] = []
            for street, houses in node["streets"].items():
                first_house = next(iter(houses.keys()))
                first_unit = houses[first_house][0]
                cands.append(
                    ServiceAddress(
                        address_id=first_unit["address_id"],
                        postal_code=req.postal_code,
                        city=city,
                        street=street,
                        house_number=first_house,
                        unit=first_unit.get("unit"),
                        premise_status=first_unit["premise_status"],
                    )
                )
            return AddressSearchResponse(candidates=cands, next_drilldown="street")

        street_node = node["streets"].get(req.street)
        if not street_node:
            return AddressSearchResponse(candidates=[], next_drilldown="done")

        # Step 3: + street → one entry per house_number
        if not req.house_number:
            cands = []
            for house, units in street_node.items():
                first = units[0]
                cands.append(
                    ServiceAddress(
                        address_id=first["address_id"],
                        postal_code=req.postal_code,
                        city=city,
                        street=req.street,
                        house_number=house,
                        unit=first.get("unit"),
                        premise_status=first["premise_status"],
                    )
                )
            return AddressSearchResponse(
                candidates=cands, next_drilldown="house_number"
            )

        # Step 4: + house_number → all units (filter decommissioned)
        units = street_node.get(req.house_number, [])
        cands = [
            ServiceAddress(
                address_id=u["address_id"],
                postal_code=req.postal_code,
                city=city,
                street=req.street,
                house_number=req.house_number,
                unit=u.get("unit"),
                premise_status=u["premise_status"],
            )
            for u in units
            if u["premise_status"] != "decommissioned"
        ]
        return AddressSearchResponse(candidates=cands, next_drilldown="done")

    # ── Move-In staging ─────────────────────────────────────────────────

    async def post_movein_staging(
        self, req: MoveInStagingRequest
    ) -> MoveInStagingResponse:
        today = self._clock()
        errors: list[str] = []

        if req.mi_date < today:
            errors.append(f"mi_date {req.mi_date.isoformat()} is in the past")
        elif (req.mi_date - today).days > 90:
            errors.append("mi_date is more than 90 days in the future")

        if not self._lookup_address(req.address_id):
            errors.append(f"unknown address_id {req.address_id}")
        if not self._lookup_customer(req.bp_id):
            errors.append(f"unknown bp_id {req.bp_id}")

        staging_doc_id = self._next_staging_id()
        if errors:
            return MoveInStagingResponse(
                staging_doc_id=staging_doc_id,
                validation_status="invalid",
                validation_errors=errors,
            )

        confirmation = self._next_confirmation(today.year)
        self._submitted[confirmation] = req.model_dump(mode="json")
        return MoveInStagingResponse(
            staging_doc_id=staging_doc_id,
            validation_status="valid",
            confirmation_number=confirmation,
        )

    # ── Helpers ─────────────────────────────────────────────────────────

    def _lookup_customer(self, bp_id: str) -> dict[str, Any] | None:
        return next((c for c in self._customers if c["bp_id"] == bp_id), None)

    def _lookup_address(self, address_id: str) -> bool:
        for node in self._addresses.values():
            for street in node["streets"].values():
                for units in street.values():
                    if any(u["address_id"] == address_id for u in units):
                        return True
        return False

    def _next_staging_id(self) -> str:
        if self._deterministic:
            self._det_counter += 1
            return f"STG-{self._det_counter:012d}"
        return f"STG-{uuid.uuid4().hex[:12].upper()}"

    def _next_confirmation(self, year: int) -> str:
        if self._deterministic:
            self._det_counter += 1
            tail = f"{self._det_counter:06d}".upper()[:6]
            # Confirmation must be uppercase A–Z0–9; pad with letters as needed.
            tail = tail.replace("0", "A").rjust(6, "A")[:6]
            return f"MI-{year}-{tail}"
        return f"MI-{year}-{secrets.token_hex(3).upper()}"
