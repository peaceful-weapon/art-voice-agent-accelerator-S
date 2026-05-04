"""Live SAP client placeholder — Phase-2 (CCAS / SAP wiring is out of scope)."""

from __future__ import annotations

from .client_base import SAPClient
from .schema import (
    AddressSearchRequest,
    AddressSearchResponse,
    CustomerSearchRequest,
    CustomerSearchResponse,
    MoveInStagingRequest,
    MoveInStagingResponse,
)

_PHASE2 = "Live SAP wiring is Phase-2 (CCAS) — see PRD §5.3"


class LiveSAPClient(SAPClient):
    async def search_customer(
        self, req: CustomerSearchRequest
    ) -> CustomerSearchResponse:
        raise NotImplementedError(_PHASE2)

    async def search_service_address(
        self, req: AddressSearchRequest
    ) -> AddressSearchResponse:
        raise NotImplementedError(_PHASE2)

    async def post_movein_staging(
        self, req: MoveInStagingRequest
    ) -> MoveInStagingResponse:
        raise NotImplementedError(_PHASE2)
