"""Redaction helpers for Enbridge POC PII.

Used by audit and conversation repos before persisting any tool args /
caller-supplied strings.  See plan §5.4.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

_EMAIL_RX = re.compile(r"^([^@]+)@(.+)$")


def sha256_hex(value: Any) -> str:
    """Stable JSON-canonical SHA-256 of arbitrary structured data."""
    if isinstance(value, (bytes, bytearray)):
        return "sha256:" + hashlib.sha256(bytes(value)).hexdigest()
    payload = json.dumps(value, sort_keys=True, default=str, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def redact_email(email: str | None) -> str | None:
    if not email:
        return email
    m = _EMAIL_RX.match(email)
    if not m:
        return "***"
    user, domain = m.group(1), m.group(2)
    if len(user) <= 1:
        masked_user = "*"
    else:
        masked_user = f"{user[0]}***"
    return f"{masked_user}@{domain}"


def redact_phone(phone: str | None) -> str | None:
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 4:
        return "***"
    last4 = digits[-4:]
    head = "+" + digits[:-7] if len(digits) >= 11 else "+1"
    return f"{head}***{last4}"
