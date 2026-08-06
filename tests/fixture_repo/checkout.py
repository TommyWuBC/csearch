"""Checkout helpers for lexical retrieval demos."""

from __future__ import annotations


def checkCheckoutFields(form: dict[str, str]) -> list[str]:
    """Validate required form fields before payment.

    Returns a list of missing field names. Callers treat a non-empty
    result as a failed checkout form check.
    """

    required = ("email", "address", "card_number")
    # Surface missing checkout form values to the caller.
    return [field for field in required if not form.get(field)]


def render_receipt(order_id: str) -> str:
    """Format a simple receipt line."""

    return f"order={order_id}"
