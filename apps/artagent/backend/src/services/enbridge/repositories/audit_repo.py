"""Append-only audit event store (per-conversation monotonically-increasing seq)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from ._client import audit_evts

_DEFAULT_TTL_DAYS = 90


async def append(
    *,
    conversation_id: str,
    agent_name: str,
    tool_name: str | None,
    event_type: str,
    args_hash: str | None = None,
    result_summary: dict[str, Any] | None = None,
    latency_ms: int | None = None,
    model_completion_id: str | None = None,
    success: bool | None = None,
    agent_version: str | None = None,
    ttl_days: int = _DEFAULT_TTL_DAYS,
) -> dict[str, Any]:
    """
    Append one audit row.  Returns the persisted document.

    ``seq`` is computed as ``(max(seq) for conversation_id) + 1`` via a
    single Mongo round-trip.  Race-safe under the unique
    ``(conversation_id, seq)`` index — on conflict we retry once.
    """
    mgr = audit_evts()

    def _insert() -> dict[str, Any]:
        for attempt in range(2):
            last = mgr.collection.find_one(
                {"conversation_id": conversation_id},
                sort=[("seq", -1)],
                projection={"seq": 1},
            )
            seq = (last or {}).get("seq", 0) + 1
            doc: dict[str, Any] = {
                "_id": f"{conversation_id}:{seq:04d}",
                "conversation_id": conversation_id,
                "seq": seq,
                "ts": datetime.now(timezone.utc).isoformat(),
                "agent_name": agent_name,
                "agent_version": agent_version,
                "tool_name": tool_name,
                "event_type": event_type,
                "args_hash": args_hash,
                "result_summary": result_summary,
                "latency_ms": latency_ms,
                "model_completion_id": model_completion_id,
                "success": success,
                "expire_at": datetime.now(timezone.utc) + timedelta(days=ttl_days),
            }
            try:
                mgr.collection.insert_one(doc)
                return doc
            except Exception as exc:  # pragma: no cover — retry path
                if attempt == 0 and "duplicate key" in str(exc).lower():
                    continue
                raise
        raise RuntimeError("audit append: exhausted retries")

    return await asyncio.to_thread(_insert)
