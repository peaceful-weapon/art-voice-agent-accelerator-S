"""
Cosmos client wrapper for the Enbridge POC.

We reuse ART's :class:`CosmosDBMongoCoreManager` (Mongo on Cosmos vCore) as
decided in the f26189e7 plan §5.6.  When we move to Cosmos NoSQL serverless
in Phase-2, this is the only file that needs to change — all repo modules
go through these accessor functions.

NOTE: Cosmos vCore has no ARM resources for collections — they are created
at app startup via :func:`ensure_collections_and_indexes`.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.cosmosdb.manager import CosmosDBMongoCoreManager

_lock = threading.Lock()
_managers: dict[str, "CosmosDBMongoCoreManager"] = {}


def _db_name() -> str:
    return os.getenv("AZURE_COSMOS_ENBRIDGE_DB", "enbridge_voice_poc")


def _get(collection: str) -> "CosmosDBMongoCoreManager":
    if collection not in _managers:
        with _lock:
            if collection not in _managers:
                # Lazy import so unit tests that don't touch Cosmos don't need
                # the full env wired up.
                from src.cosmosdb.manager import CosmosDBMongoCoreManager

                _managers[collection] = CosmosDBMongoCoreManager(
                    database_name=_db_name(),
                    collection_name=collection,
                )
    return _managers[collection]


def conversations() -> "CosmosDBMongoCoreManager":
    return _get("conversations")


def staging() -> "CosmosDBMongoCoreManager":
    return _get("staging_documents")


def audit_evts() -> "CosmosDBMongoCoreManager":
    return _get("audit_events")


# ── Bootstrap (call once on FastAPI startup) ────────────────────────────────


_BOOTSTRAPPED = False


def ensure_collections_and_indexes() -> None:
    """
    Idempotently create the 3 Enbridge collections + their TTL/lookup indexes.

    Cosmos Mongo vCore has no ARM-level collection resource, so this runs
    once at process start.  Safe to call repeatedly.
    """
    global _BOOTSTRAPPED
    if _BOOTSTRAPPED:
        return
    with _lock:
        if _BOOTSTRAPPED:
            return

        for mgr in (conversations(), staging(), audit_evts()):
            db = mgr.collection.database
            existing = set(db.list_collection_names())
            if mgr.collection.name not in existing:
                db.create_collection(mgr.collection.name)

        # TTL — each container that wants TTL has an `expire_at` date field.
        conversations().collection.create_index(
            "expire_at", expireAfterSeconds=0, name="ttl_expire_at"
        )
        audit_evts().collection.create_index(
            "expire_at", expireAfterSeconds=0, name="ttl_expire_at"
        )

        # Lookup indexes
        conversations().collection.create_index("conversation_id", name="ix_conv_id")
        staging().collection.create_index("step_id", unique=True, name="ux_step_id")
        staging().collection.create_index("bp_id", name="ix_bp_id")
        audit_evts().collection.create_index(
            [("conversation_id", 1), ("seq", 1)],
            unique=True,
            name="ux_conv_seq",
        )
        audit_evts().collection.create_index(
            "model_completion_id", name="ix_model_completion_id"
        )

        _BOOTSTRAPPED = True


def _reset_for_tests() -> None:
    """Pytest hook — drop cached managers and bootstrap flag."""
    global _BOOTSTRAPPED
    _managers.clear()
    _BOOTSTRAPPED = False
