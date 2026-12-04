"""Which NPCs sell each vendor reagent, and where. Writes data/vendors.json.

    python tools/fetch_vendors.py            # all items with a vendor price in data/items.json
    python tools/fetch_vendors.py 2894 3371  # just these items

Reads the "Sold by" list of each item's Wowhead page (Russian, Classic: Wowhead's
Forever pages refuse scripts). Run it on a machine that can reach wowhead.com, once per patch;
it makes one request per item, a second apart.

Output: {"2894": [{"npc": "...", "zone": 1519, "a": true, "h": false, "cost": 50}, ...]}
where a/h say whether Alliance/Horde can buy from the NPC.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
URLS = ["https://www.wowhead.com/classic/ru/item={id}"]   # the /forever/ pages answer 403
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) craft-profit-calc/1.0 (one-off recipe data build)",
      "Accept-Language": "ru,en;q=0.5"}
SOLD_BY = re.compile(r"id:\s*['\"]sold-by['\"]")
DATA_RE = re.compile(r"\bdata:\s*\[")


def _friendly(react: list, i: int) -> bool:
    v = react[i] if len(react) > i else None
    return v is not None and v >= 0


def _cost(raw) -> int | None:
    # "cost": [52] or [[52]] or [52, [...], [...]] -> copper
    while isinstance(raw, list) and raw:
        raw = raw[0]
    return raw if isinstance(raw, int) else None


def parse(html: str) -> list[dict]:
    m = SOLD_BY.search(html)
    if not m:
        return []
    d = DATA_RE.search(html, m.end())
    if not d:
        return []
    raw = html[d.end() - 1:]
    try:
        rows, _ = json.JSONDecoder().raw_decode(raw)
    except json.JSONDecodeError:
        # older pages use JS object syntax: quote the bare keys and retry
        end = raw.find("});")
        rows = json.loads(re.sub(r"([{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', raw[:end].rstrip().rstrip(",")))
    out = []
    for r in rows:
        react = r.get("react") or []
        loc = r.get("location") or []
        out.append({"npc": r.get("name", "?"), "id": r.get("id"), "zone": loc[0] if loc else None,
                    "a": _friendly(react, 0), "h": _friendly(react, 1), "cost": _cost(r.get("cost"))})
    return out


def main() -> None:
    items = json.loads((DATA / "items.json").read_text())
    ids = [int(x) for x in sys.argv[1:]] or [i["id"] for i in items if i.get("vendor_buy_price")]
    path = DATA / "vendors.json"
    result = json.loads(path.read_text()) if path.exists() else {}
    client = httpx.Client(timeout=30, headers=UA, follow_redirects=True)
    for item_id in ids:
        sellers: list[dict] = []
        for url in URLS:
            try:
                r = client.get(url.format(id=item_id))
            except httpx.HTTPError as e:
                print(f"{item_id}: {e}")
                continue
            if r.status_code == 200:
                sellers = parse(r.text)
                if sellers:
                    break
            time.sleep(1)
        result[str(item_id)] = sellers
        print(f"{item_id}: {len(sellers)} vendors")
        time.sleep(1)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=0) + "\n")
    print(f"wrote {path} ({sum(1 for v in result.values() if v)} items with vendors)")


if __name__ == "__main__":
    main()
