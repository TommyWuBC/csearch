"""Checkout workflow helpers for the starter eval repository."""

from __future__ import annotations


def validate_cart_items(cart: list[dict[str, object]]) -> list[str]:
    """Return validation errors for malformed shopping-cart rows."""

    errors: list[str] = []
    for index, row in enumerate(cart):
        if not row.get("sku"):
            errors.append(f"item {index} is missing a sku")
        if int(row.get("quantity", 0)) <= 0:
            errors.append(f"item {index} has invalid quantity")
    return errors


def compute_discount_total(subtotal: float, coupon: str | None) -> float:
    """Apply a simple promotional discount code."""

    if coupon == "SAVE10":
        return subtotal * 0.90
    if coupon == "HALF":
        return subtotal * 0.50
    return subtotal


def authorize_payment_token(token: str, amount_cents: int) -> bool:
    """Check whether a payment token can be charged."""

    if not token.startswith("tok_"):
        return False
    return amount_cents > 0


def build_receipt_summary(order_id: str, total_cents: int) -> str:
    """Format a short receipt summary for the customer."""

    dollars = total_cents / 100
    return f"order {order_id}: ${dollars:.2f}"

