"""Shared envelope helpers for Enbridge tool executors.

Every Enbridge tool returns a uniform shape so the LLM can reason about
success vs error consistently:

    {"success": True,  "data": {...}}
    {"success": False, "error": {"code": str, "message": str, "retryable": bool}}
"""

from __future__ import annotations

from typing import Any

from apps.artagent.backend.src.services.enbridge.sap.errors import SAPError


def envelope_ok(payload: Any) -> dict[str, Any]:
    return {"success": True, "data": payload}


def envelope_err_sap(e: SAPError) -> dict[str, Any]:
    return {
        "success": False,
        "error": {"code": e.code, "message": e.message, "retryable": e.retryable},
    }


def envelope_err(code: str, message: str, *, retryable: bool = False) -> dict[str, Any]:
    return {
        "success": False,
        "error": {"code": code, "message": message, "retryable": retryable},
    }
