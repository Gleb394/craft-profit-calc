"""Which NPCs sell each vendor reagent, and where. Writes data/vendors.json.

    python tools/fetch_vendors.py            # all items with a vendor price in data/items.json
    python tools/fetch_vendors.py 2894 3371  # just these items

Reads the "Sold by" list of each item's Wowhead page (Russian, WoW Forever first,
then Classic). Run it on a machine that can reach wowhead.com, once per patch;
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
URLS = ["https://www.wowhead.com/forever/ru/item={id}", "https://www.wowhead.com/classic/ru/item={id}"]
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) craft-profit-calc/1.0 (one-off recipe data build)",
      "Accept-Language": "ru,en;q=0.5"}
LISTVIEW = re.compile(r"new Listview\(\{(?P<head>[^{}]*?id:\s*'sold-by'.*?)data:\s*(?P<data>\[.*?\])\s*\}\);", re.S)


def parse(html: str) -> list[dict]:
    m = LISTVIEW.search(html)
    if not m:
        return []
    raw = m.group("data")
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError:
        # older pages use JS object syntax: quote the bare keys and retry
        rows = json.loads(re.sub(r"([{,])\s*([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', raw))
    out = []
    for r in rows:
        react = r.get("react") or [0, 0]
        loc = r.get("location") or []
        cost = None
        if isinstance(r.get("cost"), list) and r["cost"]:
            cost = r["cost"][0] if isinstance(r["cost"][0], int) else None
        out.append({"npc": r.get("name", "?"), "zone": loc[0] if loc else None,
                    "a": (react[0] if react else 0) >= 0, "h": (react[1] if len(react) > 1 else 0) >= 0,
                    "cost": cost})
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
