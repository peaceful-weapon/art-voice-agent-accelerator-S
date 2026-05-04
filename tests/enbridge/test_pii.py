"""PII redaction helpers."""

from __future__ import annotations

from apps.artagent.backend.src.services.enbridge.pii import (
    redact_email,
    redact_phone,
    sha256_hex,
)


def test_redact_email_basic():
    assert redact_email("aanya.patel@example.com") == "a***@example.com"


def test_redact_email_short_user():
    assert redact_email("a@example.com") == "*@example.com"


def test_redact_email_none():
    assert redact_email(None) is None


def test_redact_email_garbage():
    assert redact_email("not an email") == "***"


def test_redact_phone_e164():
    out = redact_phone("+14165551234")
    assert out and out.endswith("1234")
    assert "555" not in out


def test_redact_phone_short():
    assert redact_phone("12") == "***"


def test_sha256_hex_stable():
    a = sha256_hex({"x": 1, "y": 2})
    b = sha256_hex({"y": 2, "x": 1})  # order-independent
    assert a == b
    assert a.startswith("sha256:")
