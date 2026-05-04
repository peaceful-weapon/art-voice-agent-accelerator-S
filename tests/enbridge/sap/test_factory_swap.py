"""SAP client factory env-var swap."""

from __future__ import annotations

import pytest

from apps.artagent.backend.src.services.enbridge.sap import factory
from apps.artagent.backend.src.services.enbridge.sap.client_live import LiveSAPClient
from apps.artagent.backend.src.services.enbridge.sap.client_mock import MockSAPClient
from apps.artagent.backend.src.services.enbridge.sap.schema import (
    CustomerSearchRequest,
)


def test_factory_default_is_mock(monkeypatch):
    monkeypatch.delenv("SAP_BACKEND", raising=False)
    factory._reset_for_tests()
    assert isinstance(factory.get_sap_client(), MockSAPClient)


def test_factory_live_returns_live(monkeypatch):
    monkeypatch.setenv("SAP_BACKEND", "live")
    factory._reset_for_tests()
    client = factory.get_sap_client()
    assert isinstance(client, LiveSAPClient)


def test_factory_singleton(monkeypatch):
    monkeypatch.setenv("SAP_BACKEND", "mock")
    factory._reset_for_tests()
    a = factory.get_sap_client()
    b = factory.get_sap_client()
    assert a is b


@pytest.mark.asyncio
async def test_live_raises(monkeypatch):
    monkeypatch.setenv("SAP_BACKEND", "live")
    factory._reset_for_tests()
    client = factory.get_sap_client()
    with pytest.raises(NotImplementedError):
        await client.search_customer(
            CustomerSearchRequest(first_name="X", last_name="Y")
        )
