"""Download the game's own profession tables from wago.tools and keep only what recipes need.

    python tools/fetch_db2.py --list                 # show products/builds wago.tools knows
    python tools/fetch_db2.py [--product NAME]       # writes data/db2/*.csv

wago.tools publishes the client's DB2 tables as CSV. We take:
  SkillLineAbility  which spell belongs to which profession, learn skill, skill colours
  SpellEffect       what a spell creates (item and quantity)
  SpellReagents     reagents and counts
  ItemSparse        item names and vendor prices (only items used above)

By default it uses a product with "forever" in its name if wago.tools has one,
otherwise Classic Era (wow_classic_era). Run it on a machine that can reach
wago.tools, then build the seeds with tools/build_seed_db2.py.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "db2"
SKILL_LINES = {171, 164, 333, 202, 165, 197, 186, 185, 129, 182, 393, 356}
UA = {"User-Agent": "craft-profit-calc/1.0 (recipe seed builder)"}


def builds(client: httpx.Client) -> dict:
    r = client.get("https://wago.tools/api/builds")
    r.raise_for_status()
    return r.json()


def table(client: httpx.Client, name: str, build: str) -> list[dict]:
    r = client.get(f"https://wago.tools/db2/{name}/csv", params={"build": build})
    r.raise_for_status()
    return list(csv.DictReader(io.StringIO(r.text)))


def write(name: str, rows: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not rows:
        (OUT / f"{name}.csv").write_text("")
        return
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{name}: {len(rows)} rows")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--product")
    args = ap.parse_args()
    client = httpx.Client(timeout=300, headers=UA, follow_redirects=True)
    all_builds = builds(client)
    if args.list:
        for product, items in sorted(all_builds.items()):
            latest = items[0] if isinstance(items, list) and items else items
            print(product, latest.get("version") if isinstance(latest, dict) else latest)
        return
    product = args.product or next((p for p in all_builds if "forever" in p.lower()), "wow_classic_era")
    entries = all_builds.get(product)
    if not entries:
        sys.exit(f"wago.tools has no product {product!r}; try --list")
    build = entries[0]["version"] if isinstance(entries, list) else entries["version"]
    print(f"product {product}, build {build}")

    sla = [r for r in table(client, "SkillLineAbility", build) if int(r.get("SkillLine") or 0) in SKILL_LINES]
    spells = {r["Spell"] for r in sla}
    effects = [r for r in table(client, "SpellEffect", build)
               if r.get("SpellID") in spells and r.get("Effect") == "24"]          # 24 = create item
    reagents = [r for r in table(client, "SpellReagents", build) if r.get("SpellID") in spells]
    item_ids = {r["EffectItemType"] for r in effects}
    for r in reagents:
        item_ids.update(v for k, v in r.items() if k.startswith("Reagent_") and v not in ("", "0"))
    names = [r for r in table(client, "SpellName", build) if r.get("ID") in spells]
    items = [{k: r.get(k) for k in ("ID", "Display_lang", "BuyPrice", "SellPrice", "Bonding", "Flags_0")}
             for r in table(client, "ItemSparse", build) if r.get("ID") in item_ids]
    write("SkillLineAbility", sla)
    write("SpellEffect", effects)
    write("SpellReagents", reagents)
    write("SpellName", names)
    write("ItemSparse", items)
    (OUT / "SOURCE.txt").write_text(f"wago.tools product {product} build {build}\n")


if __name__ == "__main__":
    main()
