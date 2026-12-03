"""Glue between the database and the calculator, with caching.

The catalog (recipes) is loaded once. Market prices are reloaded only when a
new scrape arrives, and results are cached per (profile, newest scrape), so
repeat taps are instant.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

from app import db
from app.calc.profit import Calculator, Catalog, MarketView, Profile, select
from app.config import settings

_lock = threading.Lock()
_catalog: Catalog | None = None
_markets: dict[str, tuple[int, MarketView]] = {}
_results: OrderedDict = OrderedDict()
_MAX_RESULTS = 200


def catalog() -> Catalog:
    global _catalog
    with _lock:
        if _catalog is None:
            _catalog = Catalog.from_rows(db.fetch_catalog_rows())
        return _catalog


def resolve_market(profile: dict) -> str | None:
    if profile.get("market_id"):
        return profile["market_id"]
    markets = db.markets_with_data()
    ids = [m["id"] for m in markets]
    if settings.default_market in ids:
        return settings.default_market
    return ids[0] if ids else None


def market_view(market_id: str) -> tuple[int, MarketView] | None:
    latest = db.latest_scrape(market_id)
    if not latest:
        return None
    with _lock:
        cached = _markets.get(market_id)
        if cached and cached[0] == latest["id"]:
            return cached
    m = db.market(market_id)
    prices = db.market_prices(market_id)
    pop = db.popularity(market_id)
    view = MarketView(
        prices={i: int(r["price"]) for i, r in prices.items()},
        popularity={i: float(r["score"]) for i, r in pop.items()},
        ah_cut=float(m["ah_cut"]), deposit=settings.deposit_copper, seen_at=latest["taken_at"])
    with _lock:
        _markets[market_id] = (latest["id"], view)
    return latest["id"], view


def calculator(profile: dict) -> tuple[Calculator, dict] | None:
    market_id = resolve_market(profile)
    if not market_id:
        return None
    mv = market_view(market_id)
    if not mv:
        return None
    calc = Calculator(catalog(), mv[1], Profile(skills=dict(profile["skills"]),
                                                 gathered_free=profile["gathered_free"]))
    return calc, {"market_id": market_id, "scrape_id": mv[0], "seen_at": mv[1].seen_at}


def results(profile: dict, filt: str, sort: str) -> tuple[list, dict] | None:
    built = calculator(profile)
    if not built:
        return None
    calc, meta = built
    key = (tuple(sorted(profile["skills"].items())), profile["gathered_free"],
           meta["market_id"], meta["scrape_id"], filt, sort)
    with _lock:
        if key in _results:
            _results.move_to_end(key)
            return _results[key], meta
    rows = select(calc, filt, sort)
    with _lock:
        _results[key] = rows
        while len(_results) > _MAX_RESULTS:
            _results.popitem(last=False)
    return rows, meta
