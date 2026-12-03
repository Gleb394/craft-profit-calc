"""Pluggable price sources.

A price source returns one MarketData per auction house it read. The scraper
stores them, so adding a new source (another website, an addon export) means
writing one class with a `fetch()` method and registering it in `SOURCES`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Protocol


@dataclass(frozen=True)
class ItemPrice:
    item_id: int
    min_buyout: int      # copper per unit
    median_buyout: int   # copper per unit
    p25_buyout: int      # copper per unit
    quantity: int


@dataclass
class MarketData:
    market_id: str
    region: str
    name: str
    source: str
    prices: list[ItemPrice]
    house_id: int | None = None
    ruleset: str | None = None   # pvp | normal | hardcore | rp | rp_pvp
    faction: str | None = None   # alliance | horde | neutral
    ah_cut: float = 0.05
    taken_at: datetime | None = None
    notes: list[str] = field(default_factory=list)


class PriceSource(Protocol):
    name: str

    def fetch(self) -> list[MarketData]: ...


def _weighted_percentile(sorted_units: list[tuple[int, int]], q: float) -> int:
    """sorted_units: (unit price, count) ascending. Returns the price at quantile q."""
    total = sum(c for _, c in sorted_units)
    target = max(1, q * total)
    seen = 0
    for price, count in sorted_units:
        seen += count
        if seen >= target:
            return price
    return sorted_units[-1][0]


def aggregate(listings: Iterable[tuple[int, int, int]]) -> list[ItemPrice]:
    """Turn raw listings (item_id, unit price in copper, quantity) into per-item prices."""
    by_item: dict[int, dict[int, int]] = {}
    for item_id, unit_price, qty in listings:
        if unit_price <= 0 or qty <= 0:
            continue
        bucket = by_item.setdefault(item_id, {})
        bucket[unit_price] = bucket.get(unit_price, 0) + qty
    out = []
    for item_id, bucket in by_item.items():
        units = sorted(bucket.items())
        out.append(ItemPrice(
            item_id=item_id,
            min_buyout=units[0][0],
            median_buyout=_weighted_percentile(units, 0.5),
            p25_buyout=_weighted_percentile(units, 0.25),
            quantity=sum(c for _, c in units),
        ))
    return out


def build_sources(names: list[str]) -> list[PriceSource]:
    from app.prices.blizzard import BlizzardForeverSource
    from app.prices.csv_import import CsvFolderSource

    registry = {"blizzard": BlizzardForeverSource, "csv": CsvFolderSource}
    unknown = [n for n in names if n not in registry]
    if unknown:
        raise ValueError(f"unknown PRICE_SOURCE {unknown}; choose from {sorted(registry)}")
    return [registry[n]() for n in names]
