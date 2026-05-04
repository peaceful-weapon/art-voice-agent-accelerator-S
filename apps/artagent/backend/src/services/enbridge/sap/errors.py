"""
SAP error hierarchy.  Tool executors catch :class:`SAPError` and convert to
a stable ``{"success": false, "error": {...}}`` envelope so the LLM sees a
consistent shape regardless of which SAP backend is wired in.
"""

from __future__ import annotations


class SAPError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        self.code = code
        self.message = message
        self.retryable = retryable
        super().__init__(f"[{code}] {message}")


class CustomerNotFound(SAPError):
    def __init__(self, message: str = "customer not found") -> None:
        super().__init__("customer_not_found", message, retryable=False)


class AddressNotFound(SAPError):
    def __init__(self, message: str = "address not found") -> None:
        super().__init__("address_not_found", message, retryable=False)


class StagingValidationError(SAPError):
    def __init__(self, message: str) -> None:
        super().__init__("staging_validation_error", message, retryable=False)


class TransientUpstream(SAPError):
    """Only the live (Phase-2) client is expected to raise this."""

    def __init__(self, message: str) -> None:
        super().__init__("transient_upstream", message, retryable=True)
