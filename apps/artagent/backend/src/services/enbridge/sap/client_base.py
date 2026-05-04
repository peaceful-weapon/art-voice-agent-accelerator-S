"""SAP client abstract base class — single contract for mock and live."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .schema import (
    AddressSearchRequest,
    AddressSearchResponse,
    CustomerSearchRequest,
    CustomerSearchResponse,
    MoveInStagingRequest,
    MoveInStagingResponse,
)


class SAPClient(ABC):
    """Async surface for Enbridge SAP CIS interactions."""

    @abstractmethod
    async def search_customer(
        self, req: CustomerSearchRequest
    ) -> CustomerSearchResponse: ...

    @abstractmethod
    async def search_service_address(
        self, req: AddressSearchRequest
    ) -> AddressSearchResponse: ...

    @abstractmethod
    async def post_movein_staging(
        self, req: MoveInStagingRequest
    ) -> MoveInStagingResponse: ...
