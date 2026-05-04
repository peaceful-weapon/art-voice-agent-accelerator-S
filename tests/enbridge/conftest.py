"""Shared fixtures for the Enbridge POC test suite."""

from __future__ import annotations

from datetime import date

import pytest

from apps.artagent.backend.src.services.enbridge.sap import factory as sap_factory


@pytest.fixture(autouse=True)
def _reset_sap_singleton() -> None:
    """Each test gets a fresh SAP client to avoid env-var leakage."""
    sap_factory._reset_for_tests()
    yield
    sap_factory._reset_for_tests()


@pytest.fixture
def frozen_today() -> date:
    """A stable 'today' so date-validation tests don't drift."""
    return date(2026, 5, 4)
