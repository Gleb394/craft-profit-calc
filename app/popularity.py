"""How much an item trades, estimated from consecutive auction scans.

* sales per day: when the listed quantity drops between two scans and the
  lowest price didn't fall, the drop is counted as items bought. (Expired
  auctions also lower the count, so this over-estimates a little, but evenly.)
* presence: share of scans where the item was listed at all.

score = 0.7 * normalised sales per day + 0.3 * presence, where sales are
normalised on a log scale against the busiest item in the same market, so a
handful of mass-traded herbs don't squash everything else to zero.
Until a week of scans exists, presence alone is used.
"""
from __future__ import annotations

import math
from datetime import datetime

SLOW_SELLER = 0.15   # below this score an item is flagged as hard to sell
FULL_HISTORY_DAYS = 6.5


def compute(times: list[datetime], hist: dict[int, list[tuple[int, int, int]]]) -> list[tuple[int, float, float, float]]:
    """Returns (item_id, sales_per_day, presence, score) for every item seen."""
    n = len(times)
    if n == 0:
        return []
    span_days = (times[-1] - times[0]).total_seconds() / 86400 if n > 1 else 0.0
    full = span_days >= FULL_HISTORY_DAYS

    raw: dict[int, tuple[float, float]] = {}
    for item_id, points in hist.items():
        presence = len(points) / n
        sold = 0
        if n > 1:
            by_idx = {i: (price, qty) for i, price, qty in points}
            for i in range(1, n):
                prev = by_idx.get(i - 1)
                if not prev:
                    continue
                cur_price, cur_qty = by_idx.get(i, (prev[0], 0))
                if cur_qty < prev[1] and cur_price >= prev[0] * 0.99:
                    sold += prev[1] - cur_qty
        spd = sold / span_days if span_days > 0 else 0.0
        raw[item_id] = (spd, presence)

    top = max((math.log1p(s) for s, _ in raw.values()), default=0.0)
    out = []
    for item_id, (spd, presence) in raw.items():
        if full:
            norm = math.log1p(spd) / top if top > 0 else 0.0
            score = 0.7 * norm + 0.3 * presence
        else:
            score = presence
        out.append((item_id, round(spd, 2), round(presence, 3), round(score, 4)))
    return out


def from_totals(n: int, span_days: float, rows: list[tuple[int, int, int]]) -> list[tuple[int, float, float, float]]:
    """Same score as compute(), from per-item totals: (item_id, units sold, scans listed)."""
    if n == 0:
        return []
    full = span_days >= FULL_HISTORY_DAYS
    raw = {item: ((sold / span_days) if span_days > 0 and n > 1 else 0.0, listed / n)
           for item, sold, listed in rows}
    top = max((math.log1p(s) for s, _ in raw.values()), default=0.0)
    out = []
    for item_id, (spd, presence) in raw.items():
        if full:
            norm = math.log1p(spd) / top if top > 0 else 0.0
            score = 0.7 * norm + 0.3 * presence
        else:
            score = presence
        out.append((item_id, round(spd, 2), round(presence, 3), round(score, 4)))
    return out
