"""Cosmos repositories for the Enbridge POC.

Public surface intentionally tiny so swapping Mongo (POC) → NoSQL serverless
(Phase-2) is a one-file change in :mod:`_client`.
"""
from .audit_repo import append as audit_append
from .conversations_repo import upsert_disposition, upsert_started
from .staging_repo import persist_submission

__all__ = [
    "audit_append",
    "persist_submission",
    "upsert_disposition",
    "upsert_started",
]
