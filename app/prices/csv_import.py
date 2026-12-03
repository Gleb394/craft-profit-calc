"""Manual price import: CSV files, or an Auctionator SavedVariables file.

CSV format (header row required, comma or semicolon separated):

    item,price,quantity
    Peacebloom,12s 50c,340
    13446,1g 20s,15

* `item` (or `item_id` / `name`): item id or exact English item name.
* `price` (or `min_buyout` / `unit_price`): per unit, as copper (`12500`) or
  gold text (`1g 25s`, `25s`, `1.25g`).
* `quantity` is optional (defaults to 1).

Drop files into the import folder (./import) and the scraper picks them up on
its next run; the file name picks the market (`eu-111.csv` adds to market
eu-111, `mine.csv` becomes market `csv-mine`). Admins can also send a file to
the bot with /import.
"""
from __future__ import annotations

import csv
import io
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.prices import MarketData, aggregate

log = logging.getLogger(__name__)

_MONEY = re.compile(r"(?:(\d+(?:\.\d+)?)\s*g)?\s*(?:(\d+)\s*s)?\s*(?:(\d+)\s*c)?\s*$", re.I)
_MARKET_ID = re.compile(r"^(us|eu|kr|tw)-\d+$")


def parse_money(text: str) -> int:
    """'1g 2s 3c' -> 10203 copper. A bare number is copper."""
    t = text.strip().lower().replace(",", "")
    if not t:
        raise ValueError("empty price")
    if re.fullmatch(r"\d+", t):
        return int(t)
    m = _MONEY.fullmatch(t)
    if not m or not any(m.groups()):
        raise ValueError(f"can't read price {text!r}")
    g, s, c = m.groups()
    return round(float(g or 0) * 10000) + int(s or 0) * 100 + int(c or 0)


def _pick(row: dict[str, str], *names: str) -> str:
    for n in names:
        if row.get(n, "").strip():
            return row[n].strip()
    return ""


def parse_csv(text: str, name_to_id: dict[str, int]) -> tuple[list[tuple[int, int, int]], list[str]]:
    """Returns listings (item_id, unit price, qty) and a list of problems."""
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    reader.fieldnames = [f.strip().lower() for f in reader.fieldnames or []]
    listings, problems = [], []
    for n, row in enumerate(reader, start=2):
        row = {k: (v or "") for k, v in row.items() if k}
        item = _pick(row, "item_id", "item", "id", "name")
        price = _pick(row, "price", "unit_price", "min_buyout", "buyout", "median_buyout")
        if not item or not price:
            problems.append(f"line {n}: needs item and price")
            continue
        item_id = int(item) if item.isdigit() else name_to_id.get(item.lower())
        if item_id is None:
            problems.append(f"line {n}: unknown item {item!r}")
            continue
        try:
            unit = parse_money(price)
            qty = int(_pick(row, "quantity", "qty", "count") or 1)
        except ValueError as e:
            problems.append(f"line {n}: {e}")
            continue
        listings.append((item_id, unit, qty))
    return listings, problems


_AUCTIONATOR_ENTRY = re.compile(r'\["(\d+)"\]\s*=\s*\{')
_AUCTIONATOR_M = re.compile(r'\["m"\]\s*=\s*(\d+)')


def parse_auctionator(text: str) -> list[tuple[int, int, int]]:
    """Best effort: read the latest price ("m") per item id from Auctionator.lua."""
    starts = list(_AUCTIONATOR_ENTRY.finditer(text))
    listings = []
    for n, m in enumerate(starts):
        end = starts[n + 1].start() if n + 1 < len(starts) else len(text)
        price = _AUCTIONATOR_M.search(text, m.end(), min(end, m.end() + 2000))
        if price:
            listings.append((int(m.group(1)), int(price.group(1)), 1))
    return listings


def market_for_file(stem: str) -> tuple[str, str]:
    stem = stem.strip().lower()
    if _MARKET_ID.match(stem):
        return stem, stem.upper()
    safe = re.sub(r"[^a-z0-9_-]", "", stem)[:20] or "manual"
    return f"csv-{safe}", f"Manual import ({safe})"


def market_data_from_text(text: str, filename: str, name_to_id: dict[str, int],
                          default_market: tuple[str, str] | None = None) -> tuple[MarketData, list[str]]:
    stem = Path(filename).stem
    if filename.lower().endswith(".lua"):
        listings, problems, source = parse_auctionator(text), [], "auctionator"
    else:
        (listings, problems), source = parse_csv(text, name_to_id), "csv"
    market_id, name = default_market or market_for_file(stem)
    region = market_id.split("-")[0] if _MARKET_ID.match(market_id) else "manual"
    data = MarketData(market_id=market_id, region=region, name=name, source=source,
                      prices=aggregate(listings), taken_at=datetime.now(timezone.utc), notes=problems)
    return data, problems


class CsvFolderSource:
    name = "csv"

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = folder or settings.import_dir

    def fetch(self) -> list[MarketData]:
        from app import db

        if not self.folder.exists():
            return []
        files = sorted(p for p in self.folder.iterdir() if p.suffix.lower() in (".csv", ".lua"))
        if not files:
            return []
        with db.pool().connection() as conn:
            names = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM item")}
        done = self.folder / "done"
        done.mkdir(exist_ok=True)
        out = []
        for f in files:
            data, problems = market_data_from_text(f.read_text(encoding="utf-8-sig", errors="replace"),
                                                   f.name, names)
            for p in problems[:20]:
                log.warning("%s: %s", f.name, p)
            log.info("%s: %d items for market %s", f.name, len(data.prices), data.market_id)
            out.append(data)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            f.rename(done / f"{stamp}-{f.name}")
        return out
