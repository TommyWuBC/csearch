"""Inventory operations for the starter eval repository."""

from __future__ import annotations

from datetime import UTC, datetime


def normalize_sku(raw_sku: str) -> str:
    """Normalize product identifiers before storage."""

    return raw_sku.strip().upper().replace("-", "")


def reserve_stock_for_order(stock: dict[str, int], sku: str, quantity: int) -> bool:
    """Reserve stock units for a pending order."""

    normalized = normalize_sku(sku)
    available = stock.get(normalized, 0)
    if available < quantity:
        return False
    stock[normalized] = available - quantity
    return True


def release_expired_holds(holds: dict[str, datetime], cutoff: datetime) -> list[str]:
    """Release reservation holds older than a cutoff timestamp."""

    expired = [
        hold_id
        for hold_id, created_at in holds.items()
        if created_at.replace(tzinfo=UTC) < cutoff
    ]
    for hold_id in expired:
        holds.pop(hold_id, None)
    return expired


def reorder_low_stock(stock: dict[str, int], threshold: int) -> list[str]:
    """List products that should be reordered soon."""

    return [sku for sku, quantity in stock.items() if quantity <= threshold]

