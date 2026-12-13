from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Item:
    sku: str
    quantity: int
    reserved: int = 0

    @property
    def available(self) -> int:
        return self.quantity - self.reserved


class Warehouse:
    def __init__(self) -> None:
        self._items: dict[str, Item] = {}

    def get(self, sku: str) -> Item | None:
        return self._items.get(sku)

    def add(self, sku: str, quantity: int) -> Item:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        item = self._items.get(sku)
        if item is None:
            item = Item(sku, quantity)
            self._items[sku] = item
        else:
            item.quantity += quantity
        return item

    def reserve(self, sku: str, quantity: int) -> Item:
        item = self._items.get(sku)
        if item is None:
            raise KeyError(sku)
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if quantity > item.available:
            raise ValueError("not enough stock")
        item.reserved += quantity
        return item

    def release(self, sku: str, quantity: int) -> Item:
        item = self._items.get(sku)
        if item is None:
            raise KeyError(sku)
        if quantity > item.reserved:
            raise ValueError("cannot release more than reserved")
        item.reserved -= quantity
        return item

    def ship(self, sku: str, quantity: int) -> Item:
        item = self._items.get(sku)
        if item is None:
            raise KeyError(sku)
        if quantity > item.reserved:
            raise ValueError("cannot ship unreserved stock")
        item.reserved -= quantity
        item.quantity -= quantity
        return item

    def low_stock(self, threshold: int) -> list[Item]:
        items = [
            item for item in self._items.values() if item.available < threshold
        ]
        return sorted(items, key=lambda item: item.available)

    def adjust(self, sku: str, delta: int) -> Item:
        item = self._items.get(sku)
        if item is None:
            raise KeyError(sku)
        if item.quantity + delta < 0:
            raise ValueError("quantity cannot go negative")
        item.quantity += delta
        return item

    def total_units(self) -> int:
        return sum(item.quantity for item in self._items.values())
