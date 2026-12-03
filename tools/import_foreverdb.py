"""Merge WoW Forever's own recipes (600+ new ones, real skill colours) from ForeverDB.

The seed files in data/ come from Classic Era data. ForeverDB (https://foreverdb.net)
has the Forever recipe list. Its API needs a free key (log in with Battle.net at
https://foreverdb.net/developers and request one) and a visible credit link if you
publish anything built on it. Its data is GPL v3.

    FOREVERDB_API_KEY=... python tools/import_foreverdb.py            # all professions
    FOREVERDB_API_KEY=... python tools/import_foreverdb.py alchemy --raw raw/

Then commit the changed data/ files and restart the bot (seeds load on start).

STATUS: written from ForeverDB's published field list without a key to test
against, so field names may need adjusting. Run with --raw first to save the
API's answers and compare them with `recipe_from_api` below.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE = "https://foreverdb.net/api/v1"
SLUGS = {"alchemy": "alchemy", "blacksmithing": "blacksmithing", "enchanting": "enchanting",
         "engineering": "engineering", "leatherworking": "leatherworking", "tailoring": "tailoring",
         "mining": "mining", "cooking": "cooking", "first-aid": "first_aid"}


def first(d: dict, *keys, default=None):
    for k in keys:
        cur = d
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if cur is not None:
            return cur
    return default


def recipe_from_api(slug: str, r: dict) -> dict | None:
    product = first(r, "creates.id", "creates.itemId", "product.id", "item.id", "itemId", "createsItemId")
    if not product:
        return None  # enchants on gear etc. make no tradeable item
    learn = int(first(r, "skill.orange", "skill.learn", "skill.required", "requiredSkill", default=0))
    yellow = first(r, "skill.yellow")
    green = first(r, "skill.green")
    grey = first(r, "skill.gray", "skill.grey")
    estimated = None in (yellow, green, grey)
    made = first(r, "creates", "makes", default={}) or {}
    qmin = first(made, "min", "count", "quantity", default=1) if isinstance(made, dict) else 1
    qmax = first(made, "max", "count", "quantity", default=qmin) if isinstance(made, dict) else qmin
    reagents = []
    for x in first(r, "reagents", default=[]) or []:
        iid = first(x, "id", "itemId", "item.id")
        qty = first(x, "count", "quantity", "qty", "amount", default=1)
        if iid:
            reagents.append({"item_id": int(iid), "qty": int(qty), "_name": first(x, "name", "item.name")})
    if not reagents:
        return None
    sources = first(r, "learnedFrom.sources", default=[]) or []
    kinds = {str(first(s, "type", "kind", default="")).lower() for s in sources if isinstance(s, dict)}
    source = next((k for k in ("trainer", "vendor", "quest", "drop") if k in kinds), "trainer")
    return {
        "id": f"{SLUGS[slug]}-{int(product)}",
        "name": first(r, "name", "creates.name", default=f"item {product}"),
        "product_item_id": int(product),
        "product_qty_min": qmin, "product_qty_max": qmax,
        "learn_skill": learn,
        "yellow_at": int(yellow if yellow is not None else learn + 25),
        "green_at": int(green if green is not None else learn + 40),
        "grey_at": int(grey if grey is not None else learn + 55),
        "colors_estimated": estimated,
        "source": source,
        "reagents": reagents,
        "_product_name": first(r, "creates.name", "item.name", "name"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("professions", nargs="*", default=list(SLUGS))
    ap.add_argument("--raw", type=Path, help="also save the raw API pages here")
    args = ap.parse_args()
    key = os.getenv("FOREVERDB_API_KEY")
    if not key:
        sys.exit("Set FOREVERDB_API_KEY (see https://foreverdb.net/developers)")
    client = httpx.Client(timeout=60, headers={"X-API-Key": key, "User-Agent": "craft-profit-calc/1.0 (seed import)"})

    items = {i["id"]: i for i in json.loads((DATA / "items.json").read_text())}
    for slug in args.professions:
        offset, fetched = 0, []
        while True:
            r = client.get(f"{BASE}/professions/{slug}", params={"limit": 100, "offset": offset})
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", 10)))
                continue
            r.raise_for_status()
            body = r.json()
            if args.raw:
                args.raw.mkdir(parents=True, exist_ok=True)
                (args.raw / f"{slug}-{offset}.json").write_text(json.dumps(body, indent=1))
            page = first(body, "data.recipes", "data", default=[])
            page = page if isinstance(page, list) else []
            fetched.extend(page)
            nxt = first(body, "meta.next", "meta.nextOffset")
            if not page or not nxt:
                break
            offset += len(page)
            time.sleep(2.1)  # free tier: 30 requests a minute

        path = DATA / "recipes" / f"{SLUGS[slug]}.json"
        seed = json.loads(path.read_text())
        by_id = {r["id"]: r for r in seed["recipes"]}
        added = 0
        for raw in fetched:
            rec = recipe_from_api(slug, raw)
            if not rec:
                continue
            for x in rec["reagents"]:
                name = x.pop("_name", None)
                if x["item_id"] not in items:
                    items[x["item_id"]] = {"id": x["item_id"], "name": name or f"item {x['item_id']}",
                                           "vendor_buy_price": None, "vendor_sell_price": 0}
            pname = rec.pop("_product_name", None)
            if rec["product_item_id"] not in items:
                items[rec["product_item_id"]] = {"id": rec["product_item_id"], "name": pname or rec["name"],
                                                 "vendor_buy_price": None, "vendor_sell_price": 0}
            added += rec["id"] not in by_id
            by_id[rec["id"]] = rec
        seed["recipes"] = sorted(by_id.values(), key=lambda r: (r["learn_skill"], r["name"]))
        if "ForeverDB" not in seed.get("source", ""):
            seed["source"] = seed.get("source", "") + " + ForeverDB.net (GPL v3)"
        path.write_text(json.dumps(seed, indent=1) + "\n")
        print(f"{slug}: {len(fetched)} from ForeverDB, {added} new, {len(seed['recipes'])} total")

    (DATA / "items.json").write_text(json.dumps(sorted(items.values(), key=lambda i: i["id"]), indent=0) + "\n")


if __name__ == "__main__":
    main()
