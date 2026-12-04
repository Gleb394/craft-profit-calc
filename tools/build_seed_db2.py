"""Rebuild data/recipes/*.json from the game's own tables (data/db2, see fetch_db2.py).

    python tools/build_seed_db2.py            # compare with current seeds, then write
    python tools/build_seed_db2.py --dry-run  # only print the comparison

Reagent lists, quantities and skill colours come straight from the client data,
so nothing is dropped (the older wow-classic-items data left some vendor
reagents out, e.g. Rhapsody Malt in Beer Basted Boar Ribs). The learn source
(trainer / vendor / drop) and Russian names are kept from the current seeds.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DB2 = DATA / "db2"                 # WoW Forever tables (wago.tools product "wowf")
DB2_CLASSIC = DATA / "db2_classic"  # Classic Era tables: fills spells the Forever tables lack
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_seed import VENDOR_REAGENTS  # noqa: E402

SKILL_LINE_SLUG = {171: "alchemy", 164: "blacksmithing", 333: "enchanting", 202: "engineering",
                   165: "leatherworking", 197: "tailoring", 186: "mining", 185: "cooking", 129: "first_aid"}


def rows(name: str, base: Path = DB2) -> list[dict]:
    path = base / f"{name}.csv"
    if not path.exists() or not path.stat().st_size:
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def num(r: dict, *keys: str, default: float = 0.0) -> float:
    for k in keys:
        v = r.get(k)
        if v not in (None, ""):
            try:
                return float(v)
            except ValueError:
                pass
    return default


def build(base: Path = DB2) -> tuple[dict[str, list[dict]], dict[int, dict]]:
    sla = rows("SkillLineAbility", base)
    effects: dict[str, dict] = {}
    for e in rows("SpellEffect", base):
        effects.setdefault(e["SpellID"], e)          # first create-item effect of the spell
    reagents: dict[str, list[tuple[int, int]]] = {}
    for r in rows("SpellReagents", base):
        pairs = []
        for i in range(8):
            item = int(num(r, f"Reagent_{i}"))
            count = int(num(r, f"ReagentCount_{i}"))
            if item > 0 and count > 0:
                pairs.append((item, count))
        reagents[r["SpellID"]] = pairs
    spell_names = {r["ID"]: r.get("Name_lang", "") for r in rows("SpellName", base)}
    item_rows = {int(r["ID"]): r for r in rows("ItemSparse", base)}

    out: dict[str, list[dict]] = {s: [] for s in SKILL_LINE_SLUG.values()}
    for a in sla:
        slug = SKILL_LINE_SLUG.get(int(num(a, "SkillLine")))
        spell = a["Spell"]
        e = effects.get(spell)
        if not slug or not e or not reagents.get(spell):
            continue
        product = int(num(e, "EffectItemType"))
        if not product or product not in item_rows:     # item missing from the client: test/unused spell
            continue
        if any(i not in item_rows for i, _ in reagents[spell]):
            continue
        # created count = base points + a roll of 1..die sides (die sides 1 = exactly base + 1)
        base = int(num(e, "EffectBasePoints", "EffectBasePointsF"))
        dice = int(num(e, "EffectDieSides"))
        qmin = max(1, base + (1 if dice >= 1 else 0))
        qmax = max(qmin, base + dice)
        low = int(num(a, "TrivialSkillLineRankLow"))
        high = int(num(a, "TrivialSkillLineRankHigh"))
        learn = int(num(a, "MinSkillLineRank"))
        if high <= 0:
            continue
        if low <= 0:
            low = high
        name = (item_rows.get(product) or {}).get("Display_lang") or spell_names.get(spell) or f"item {product}"
        out[slug].append({
            "id": f"{slug}-{product}",
            "spell_id": int(spell),
            "name": name,
            "product_item_id": product,
            "product_qty_min": qmin,
            "product_qty_max": qmax,
            "learn_skill": learn,
            "yellow_at": low,
            "green_at": (low + high) // 2,
            "grey_at": high,
            "colors_estimated": False,
            "source": "trainer",
            "reagents": [{"item_id": i, "qty": q} for i, q in reagents[spell]],
        })
    return out, item_rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep-old", action="store_true",
                    help="keep recipes that only the old data has (default: drop, the game no longer has them)")
    args = ap.parse_args()
    if not (DB2 / "SkillLineAbility.csv").exists():
        sys.exit("data/db2 is empty: run tools/fetch_db2.py first")
    new, item_rows = build(DB2)
    if DB2_CLASSIC.exists():   # spells missing from the Forever tables (e.g. Minor Healing Potion)
        classic, classic_items = build(DB2_CLASSIC)
        for slug, recipes in classic.items():
            have = {r["id"] for r in new[slug]}
            new[slug].extend(r for r in recipes if r["id"] not in have)
        item_rows = {**classic_items, **item_rows}
    items = {i["id"]: i for i in json.loads((DATA / "items.json").read_text())}
    vendor_names = {n.lower() for n in VENDOR_REAGENTS}

    total_changed = 0
    for slug, recipes in new.items():
        path = DATA / "recipes" / f"{slug}.json"
        old = {r["id"]: r for r in json.loads(path.read_text())["recipes"]} if path.exists() else {}
        merged: dict[str, dict] = {}
        changed = added = 0
        for r in recipes:
            if r["id"] in merged:          # two spells make the same item: keep the lower-skill one
                if r["learn_skill"] >= merged[r["id"]]["learn_skill"]:
                    continue
            prev = old.get(r["id"])
            if prev:
                r["source"] = prev.get("source", "trainer")
                # the client tables don't hold the skill needed to learn (nearly all say 1),
                # so keep the known value; also keeps any estimate made on an earlier run
                r["learn_skill"] = prev["learn_skill"]
                if prev.get("learn_estimated"):
                    r["learn_estimated"] = True
                if sorted((x["item_id"], x["qty"]) for x in prev["reagents"]) != \
                        sorted((x["item_id"], x["qty"]) for x in r["reagents"]):
                    changed += 1
                    if changed <= 5:
                        print(f"  {slug}: {r['name']}: {prev['reagents']} -> {r['reagents']}")
            else:
                # the client tables don't hold trainer skill requirements (nearly all say 1);
                # in Classic the requirement is usually 20 below where the recipe turns yellow
                added += 1
                r["source"] = "trainer"
                if r["learn_skill"] <= 1 and r["yellow_at"] > 21:
                    r["learn_skill"] = r["yellow_at"] - 20
                    r["learn_estimated"] = True
            merged[r["id"]] = r
        only_old = [o for rid, o in old.items() if rid not in merged]
        kept = only_old if args.keep_old else []
        print(f"{slug}: {len(merged)} from game data ({changed} reagent lists fixed, {added} new), "
              f"{len(only_old)} only in old data ({'kept' if args.keep_old else 'dropped'})")
        total_changed += changed
        if not args.dry_run:
            final = sorted(list(merged.values()) + kept, key=lambda r: (r["learn_skill"], r["name"]))
            path.write_text(json.dumps({"profession": slug,
                                        "source": "game client data via wago.tools; older entries from wow-classic-items",
                                        "recipes": final}, indent=1, ensure_ascii=False) + "\n")
        for r in merged.values():
            for iid in [r["product_item_id"], *(x["item_id"] for x in r["reagents"])]:
                if iid in items:
                    continue
                src = item_rows.get(iid, {})
                name = src.get("Display_lang") or f"item {iid}"
                items[iid] = {"id": iid, "name": name,
                              "vendor_buy_price": int(num(src, "BuyPrice")) or None if name.lower() in vendor_names else None,
                              "vendor_sell_price": int(num(src, "SellPrice"))}
    for i in items.values():   # vendor-sold reagents get their vendor price
        if i["name"].lower() in vendor_names and not i.get("vendor_buy_price"):
            src = item_rows.get(i["id"], {})
            i["vendor_buy_price"] = int(num(src, "BuyPrice")) or max(1, i.get("vendor_sell_price", 0) * 4)
    print(f"total reagent lists fixed: {total_changed}")
    if not args.dry_run:
        (DATA / "items.json").write_text(json.dumps(sorted(items.values(), key=lambda i: i["id"]), indent=0,
                                                    ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
