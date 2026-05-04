"""Enbridge SAP CIS mock + future-live client surface."""
from .factory import get_sap_client
from .schema import (
    AddressSearchRequest,
    AddressSearchResponse,
    CustomerRecord,
    CustomerSearchRequest,
    CustomerSearchResponse,
    MoveInStagingRequest,
    MoveInStagingResponse,
    ServiceAddress,
)
from .strict_schema import to_strict_schema

__all__ = [
    "AddressSearchRequest",
    "AddressSearchResponse",
    "CustomerRecord",
    "CustomerSearchRequest",
    "CustomerSearchResponse",
    "MoveInStagingRequest",
    "MoveInStagingResponse",
    "ServiceAddress",
    "get_sap_client",
    "to_strict_schema",
]
