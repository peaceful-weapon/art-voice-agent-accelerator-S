"""Idempotent persistence of MoveIn staging documents."""

from __future__ import annotations

import asyncio
from typing import Any

from ..sap.schema import MoveInStagingRequest, MoveInStagingResponse
from ._client import staging


async def persist_submission(
    *,
    req: MoveInStagingRequest,
    resp: MoveInStagingResponse,
    model_completion_id: str,
) -> dict[str, Any]:
    """
    Persist a Move-In submission with replay-safe semantics.

    The Cosmos document ``_id`` is ``"{bp_id}:{conversation_id}"`` and a
    ``step_id`` of ``"submit_movein:{model_completion_id}"`` is the
    idempotency key.  Same model completion → no-op return of existing doc.
    Different completion id for the same ``(bp, conv)`` → hard error
    (callers must never re-submit a different payload without going back
    through readback).
    """
    mgr = staging()
    step_id = f"submit_movein:{model_completion_id}"
    doc_id = f"{req.bp_id}:{req.conversation_id}"
    body: dict[str, Any] = {
        "_id": doc_id,
        "bp_id": req.bp_id,
        "conversation_id": req.conversation_id,
        "step_id": step_id,
        "captured_at": req.captured_at.isoformat(),
        "captured_by_agent": req.captured_by_agent,
        "request": req.model_dump(mode="json"),
        "response": resp.model_dump(mode="json"),
    }

    def _upsert() -> dict[str, Any]:
        existing = mgr.collection.find_one({"_id": doc_id})
        if existing is not None:
            if existing.get("step_id") == step_id:
                return existing
            raise RuntimeError(
                f"staging conflict {doc_id}: existing step_id="
                f"{existing.get('step_id')!r} new={step_id!r}"
            )
        mgr.collection.insert_one(body)
        return body

    return await asyncio.to_thread(_upsert)
