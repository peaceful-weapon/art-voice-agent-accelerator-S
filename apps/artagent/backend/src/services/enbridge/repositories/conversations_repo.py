"""Conversation envelope upserts (start, disposition flip)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from ..pii import redact_email, redact_phone
from ._client import conversations

_TTL_DAYS = 30

Disposition = Literal["in_progress", "submitted", "abandoned", "escalated", "failed"]


async def upsert_started(
    *,
    conversation_id: str,
    caller_phone_e164: str | None = None,
) -> dict[str, Any]:
    mgr = conversations()
    doc: dict[str, Any] = {
        "_id": conversation_id,
        "conversation_id": conversation_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "caller_phone_redacted": redact_phone(caller_phone_e164),
        "personas_visited": [],
        "handoffs": [],
        "turns": [],
        "disposition": "in_progress",
        "expire_at": datetime.now(timezone.utc) + timedelta(days=_TTL_DAYS),
    }

    def _upsert() -> dict[str, Any]:
        existing = mgr.collection.find_one({"_id": conversation_id})
        if existing is not None:
            return existing
        mgr.collection.insert_one(doc)
        return doc

    return await asyncio.to_thread(_upsert)


async def upsert_disposition(
    *,
    conversation_id: str,
    disposition: Disposition,
    outcome: dict[str, Any] | None = None,
    customer_context: dict[str, Any] | None = None,
) -> None:
    mgr = conversations()
    update: dict[str, Any] = {
        "disposition": disposition,
        "ended_at": datetime.now(timezone.utc).isoformat(),
    }
    if outcome:
        update["outcome"] = outcome
    if customer_context:
        # Always store redacted variants of email/phone.
        update["customer_context"] = {
            "bp_id": customer_context.get("bp_id"),
            "first_name": customer_context.get("first_name"),
            "last_name": customer_context.get("last_name"),
            "email_redacted": redact_email(customer_context.get("email")),
            "phone_redacted": redact_phone(customer_context.get("phone")),
        }

    def _update() -> None:
        mgr.collection.update_one(
            {"_id": conversation_id}, {"$set": update}, upsert=False
        )

    await asyncio.to_thread(_update)
