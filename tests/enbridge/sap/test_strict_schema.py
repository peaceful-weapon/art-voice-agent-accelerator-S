"""Strict-schema shim invariants."""

from __future__ import annotations

import json

import jsonschema
import pytest

from apps.artagent.backend.src.services.enbridge.sap.schema import (
    AddressSearchRequest,
    CustomerSearchRequest,
    MoveInStagingRequest,
)
from apps.artagent.backend.src.services.enbridge.sap.strict_schema import (
    to_strict_schema,
)

ALL_MODELS = [CustomerSearchRequest, AddressSearchRequest, MoveInStagingRequest]


def _walk_objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for v in node.values():
            yield from _walk_objects(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_objects(v)


@pytest.mark.parametrize("model", ALL_MODELS)
def test_no_refs_or_defs(model):
    schema = to_strict_schema(model)
    text = json.dumps(schema)
    assert "$defs" not in schema
    assert "$ref" not in text


@pytest.mark.parametrize("model", ALL_MODELS)
def test_additional_properties_false_everywhere(model):
    schema = to_strict_schema(model)
    for node in _walk_objects(schema):
        assert node.get("additionalProperties") is False, node


@pytest.mark.parametrize("model", ALL_MODELS)
def test_all_top_level_props_required(model):
    schema = to_strict_schema(model)
    assert set(schema["required"]) == set(schema["properties"].keys())


@pytest.mark.parametrize("model", ALL_MODELS)
def test_no_unsupported_formats(model):
    schema = to_strict_schema(model)
    text = json.dumps(schema)
    for fmt in ("\"format\": \"email\"", "\"format\": \"date-time\"", "\"format\": \"date\""):
        assert fmt not in text


def test_round_trip_validates_movein():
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
    schema = to_strict_schema(MoveInStagingRequest)
    jsonschema.validate(payload, schema)
    MoveInStagingRequest.model_validate(payload)


def test_round_trip_rejects_extra_field_at_validator():
    schema = to_strict_schema(CustomerSearchRequest)
    bad = {"first_name": "A", "last_name": "B", "email": None, "phone": None, "extra": 1}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)
