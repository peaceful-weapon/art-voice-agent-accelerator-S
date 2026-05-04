"""
Pydantic v2 schemas for the Enbridge SAP CIS mock surface.

Source of truth for tool parameter shapes — the Realtime model sees these
shapes (translated by ``strict_schema.to_strict_schema``) and the executor
uses them as the validation gate before any business logic runs.

PRD reference: §5.1 (schemas) + §6.2 (tool parameter shape).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# Strict by default — extra fields rejected; the LLM must obey the schema.
_STRICT = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ── Customer search ──────────────────────────────────────────────────────────


class CustomerSearchRequest(BaseModel):
    model_config = _STRICT
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: Optional[EmailStr] = None
    # E.164 — caller-side prompt prepends +1 for spoken NA numbers
    phone: Optional[str] = Field(default=None, pattern=r"^\+[1-9]\d{6,14}$")

    @field_validator("phone", mode="before")
    @classmethod
    def _normalize_phone(cls, v: Optional[str]) -> Optional[str]:
        if not isinstance(v, str):
            return v
        return v.replace(" ", "").replace("-", "")


class ServiceAddress(BaseModel):
    model_config = _STRICT
    address_id: str
    postal_code: str = Field(min_length=3, max_length=10)
    city: str
    street: str
    house_number: str
    unit: Optional[str] = None
    premise_status: Literal["active", "vacant", "decommissioned"]


class CustomerRecord(BaseModel):
    model_config = _STRICT
    bp_id: str = Field(pattern=r"^BP\d{8}$")
    first_name: str
    last_name: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    current_service_addresses: list[ServiceAddress] = Field(default_factory=list)


class CustomerSearchResponse(BaseModel):
    model_config = _STRICT
    matches: list[CustomerRecord]
    match_quality: Literal["exact", "partial", "none"]


# ── Address search (paged drilldown) ─────────────────────────────────────────


class AddressSearchRequest(BaseModel):
    model_config = _STRICT
    postal_code: str = Field(min_length=3, max_length=10)
    city: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None


class AddressSearchResponse(BaseModel):
    model_config = _STRICT
    candidates: list[ServiceAddress]
    next_drilldown: Literal["city", "street", "house_number", "done"]


# ── Move-In staging document (ZEXTMIO2) ──────────────────────────────────────


class MoveInStagingRequest(BaseModel):
    model_config = _STRICT
    conversation_id: str = Field(min_length=8)
    bp_id: str = Field(pattern=r"^BP\d{8}$")
    address_id: str
    mi_date: date
    occupancy: Literal["owner", "tenant"]
    contact_email: EmailStr
    ebill_opt_in: bool
    captured_at: datetime
    captured_by_agent: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{2,40}@v\d+\.\d+$")


class MoveInStagingResponse(BaseModel):
    model_config = _STRICT
    staging_doc_id: str
    validation_status: Literal["valid", "invalid"]
    validation_errors: list[str] = Field(default_factory=list)
    confirmation_number: Optional[str] = Field(
        default=None, pattern=r"^MI-\d{4}-[A-Z0-9]{6}$"
    )


# Pydantic v2 resolves forward refs on first use, but be explicit so test
# imports that touch only one symbol don't trigger a partial graph.
CustomerRecord.model_rebuild()
