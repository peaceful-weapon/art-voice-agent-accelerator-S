"""Env-toggled SAP client singleton."""

from __future__ import annotations

import os
import threading

from .client_base import SAPClient
from .client_live import LiveSAPClient
from .client_mock import MockSAPClient

_lock = threading.Lock()
_singleton: SAPClient | None = None


def get_sap_client() -> SAPClient:
    """
    Return the process-wide SAP client.

    Switched by the ``SAP_BACKEND`` environment variable:
      * ``mock`` (default) → :class:`MockSAPClient` (in-memory fixtures)
      * ``live`` → :class:`LiveSAPClient` (raises ``NotImplementedError``)
    """
    global _singleton
    if _singleton is None:
        with _lock:
            if _singleton is None:
                backend = os.getenv("SAP_BACKEND", "mock").lower()
                _singleton = LiveSAPClient() if backend == "live" else MockSAPClient()
    return _singleton


def _reset_for_tests() -> None:
    """Pytest hook — call between tests that monkey-patch ``SAP_BACKEND``."""
    global _singleton
    _singleton = None
