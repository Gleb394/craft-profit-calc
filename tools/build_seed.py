"""Build the recipe seed files in data/ from the wow-classic-items dataset.

Source: the npm package `wow-classic-items` 2.0.1 (MIT licence, Nakroma),
file data/json/data.json. Download it with:

    curl -sL "$(npm view wow-classic-items@2.0.1 dist.tarball)" | tar xz
    python tools/build_seed.py package/data/json/data.json

That dataset is Classic Era (1.x) data. WoW Forever adds its own recipes on
top, which tools/import_foreverdb.py can merge in. Skill colours are not in the
dataset, so they are estimated here and marked with "colors_estimated": true.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Item ids above this are from The Burning Crusade or later.
MAX_CLASSIC_ITEM_ID = 23400

# Burning Crusade materials whose ids fall below that line.
TBC_IDS = {
    21877, 21881, 21882, 21884, 21885, 21886, 21887,
    *range(21840, 21846), *range(22445, 22458), *range(22572, 22579),
    *range(22785, 22795), 20815, 20816, 20817, 20963,
}

PROFESSIONS = [
    # slug, name, kind, dataset category
    ("alchemy", "Alchemy", "crafting", "Alchemy"),
    ("blacksmithing", "Blacksmithing", "crafting", "Blacksmithing"),
    ("enchanting", "Enchanting", "crafting", "Enchanting"),
    ("engineering", "Engineering", "crafting", "Engineering"),
    ("leatherworking", "Leatherworking", "crafting", "Leatherworking"),
    ("tailoring", "Tailoring", "crafting", "Tailoring"),
    ("mining", "Mining", "gathering", "Mining"),  # smelting recipes
    ("herbalism", "Herbalism", "gathering", None),
    ("skinning", "Skinning", "gathering", None),
    ("cooking", "Cooking", "secondary", "Cooking"),
    ("first_aid", "First Aid", "secondary", "First Aid"),
]

# Reagents that trade-goods vendors sell in Classic.
VENDOR_REAGENTS = [
    "Empty Vial", "Leaded Vial", "Crystal Vial", "Imbued Vial",
    "Coarse Thread", "Fine Thread", "Silken Thread", "Heavy Silken Thread", "Rune Thread",
    "Gray Dye", "Red Dye", "Blue Dye", "Green Dye", "Yellow Dye", "Purple Dye",
    "Black Dye", "Orange Dye", "Pink Dye", "Bleach",
    "Salt", "Weak Flux", "Strong Flux",
    "Simple Wood", "Star Wood",
    "Refreshing Spring Water", "Ice Cold Milk", "Mild Spices", "Hot Spices",
    "Soothing Spices", "Simple Flour", "Fine Flour",
    "Spool of Light Chartreuse Silk Thread", "Holy Spring Water",
    # cooking and drink ingredients sold by cooking suppliers / innkeepers
    "Rhapsody Malt", "Stormwind Seasoning Herbs", "Holiday Spices", "Skin of Dwarven Stout",
    "Flagon of Mead", "Jug of Bourbon", "Bottle of Pinot Noir", "Moonberry Juice",
    "Sweet Nectar", "Melon Juice", "Morning Glory Dew",
    # other trade supplies
    "Fishing Line", "Nightcrawlers", "Shiny Bauble",
]

# (item name, profession, skill needed). Classic values; skinning follows
# the usual "mob level x 5" rule for the level band where the leather drops.
GATHER_NODES = [
    ("Peacebloom", "herbalism", 1), ("Silverleaf", "herbalism", 1),
    ("Earthroot", "herbalism", 15), ("Mageroyal", "herbalism", 50),
    ("Swiftthistle", "herbalism", 50), ("Briarthorn", "herbalism", 70),
    ("Stranglekelp", "herbalism", 85), ("Bruiseweed", "herbalism", 100),
    ("Wild Steelbloom", "herbalism", 115), ("Grave Moss", "herbalism", 120),
    ("Kingsblood", "herbalism", 125), ("Liferoot", "herbalism", 150),
    ("Fadeleaf", "herbalism", 160), ("Goldthorn", "herbalism", 170),
    ("Khadgar's Whisker", "herbalism", 185), ("Wintersbite", "herbalism", 195),
    ("Firebloom", "herbalism", 205), ("Purple Lotus", "herbalism", 210),
    ("Wildvine", "herbalism", 210), ("Arthas' Tears", "herbalism", 220),
    ("Sungrass", "herbalism", 230), ("Blindweed", "herbalism", 235),
    ("Ghost Mushroom", "herbalism", 245), ("Gromsblood", "herbalism", 250),
    ("Golden Sansam", "herbalism", 260), ("Dreamfoil", "herbalism", 270),
    ("Mountain Silversage", "herbalism", 280), ("Plaguebloom", "herbalism", 285),
    ("Icecap", "herbalism", 290), ("Black Lotus", "herbalism", 300),
    ("Copper Ore", "mining", 1), ("Rough Stone", "mining", 1),
    ("Tin Ore", "mining", 65), ("Coarse Stone", "mining", 65),
    ("Silver Ore", "mining", 75), ("Iron Ore", "mining", 125),
    ("Heavy Stone", "mining", 125), ("Gold Ore", "mining", 155),
    ("Mithril Ore", "mining", 175), ("Solid Stone", "mining", 175),
    ("Truesilver Ore", "mining", 230), ("Dark Iron Ore", "mining", 230),
    ("Thorium Ore", "mining", 245), ("Dense Stone", "mining", 245),
    ("Ruined Leather Scraps", "skinning", 1), ("Light Leather", "skinning", 1),
    ("Light Hide", "skinning", 1), ("Medium Leather", "skinning", 100),
    ("Medium Hide", "skinning", 100), ("Heavy Leather", "skinning", 150),
    ("Heavy Hide", "skinning", 150), ("Thick Leather", "skinning", 200),
    ("Thick Hide", "skinning", 200), ("Rugged Leather", "skinning", 250),
    ("Rugged Hide", "skinning", 250),
]


def estimate_colors(learn: int) -> tuple[int, int, int]:
    """Rough orange/yellow/green/grey bands used when real values are missing."""
    return learn + 25, learn + 40, learn + 55


def main(path: str) -> None:
    raw = json.loads(Path(path).read_text())
    by_id = {i["itemId"]: i for i in raw}
    by_name: dict[str, dict] = {}
    for i in raw:
        if i["itemId"] <= MAX_CLASSIC_ITEM_ID:
            by_name.setdefault(i["name"], i)

    used_items: set[int] = set()
    out_recipes: dict[str, list] = {p[0]: [] for p in PROFESSIONS}
    cat_to_slug = {p[3]: p[0] for p in PROFESSIONS if p[3]}

    for item in raw:
        if item["itemId"] > MAX_CLASSIC_ITEM_ID or item["itemId"] in TBC_IDS:
            continue
        for cb in item.get("createdBy") or []:
            slug = cat_to_slug.get(cb.get("category"))
            skill = cb.get("requiredSkill") or 0
            if not slug or skill > 300:
                continue
            reagents = cb.get("reagents") or []
            if not reagents or any(r["itemId"] > MAX_CLASSIC_ITEM_ID or r["itemId"] in TBC_IDS
                                or r["itemId"] not in by_id for r in reagents):
                continue
            source = "trainer"
            if cb.get("recipes"):
                rec = by_id.get(cb["recipes"][0]) or {}
                cat = (rec.get("source") or {}).get("category", "")
                source = {"Vendor": "vendor", "Quest": "quest"}.get(cat, "drop" if cat else "recipe")
            y, g, gr = estimate_colors(skill)
            qmin, qmax = (cb.get("amount") or [1, 1])[:2]
            rid = f"{slug}-{item['itemId']}"
            if any(r["id"] == rid for r in out_recipes[slug]):
                continue
            out_recipes[slug].append({
                "id": rid,
                "name": item["name"],
                "product_item_id": item["itemId"],
                "product_qty_min": qmin,
                "product_qty_max": qmax,
                "learn_skill": skill,
                "yellow_at": y, "green_at": g, "grey_at": gr,
                "colors_estimated": True,
                "source": source,
                "reagents": [{"item_id": r["itemId"], "qty": r["amount"]} for r in reagents],
            })
            used_items.add(item["itemId"])
            used_items.update(r["itemId"] for r in reagents)

    nodes = []
    for name, prof, skill in GATHER_NODES:
        it = by_name.get(name)
        if not it:
            print(f"warning: gather item not found: {name}", file=sys.stderr)
            continue
        nodes.append({"item_id": it["itemId"], "profession": prof, "skill_required": skill})
        used_items.add(it["itemId"])

    vendor_ids = set()
    for name in VENDOR_REAGENTS:
        it = by_name.get(name)
        if it:
            vendor_ids.add(it["itemId"])
            used_items.add(it["itemId"])

    items = []
    for iid in sorted(used_items):
        it = by_id[iid]
        items.append({
            "id": iid,
            "name": it["name"],
            "vendor_buy_price": it.get("vendorPrice") if iid in vendor_ids else None,
            "vendor_sell_price": it.get("sellPrice") or 0,
        })

    DATA.mkdir(exist_ok=True)
    (DATA / "recipes").mkdir(exist_ok=True)
    (DATA / "professions.json").write_text(json.dumps(
        [{"id": s, "name": n, "kind": k} for s, n, k, _ in PROFESSIONS], indent=1) + "\n")
    (DATA / "items.json").write_text(json.dumps(items, indent=0) + "\n")
    (DATA / "gather_nodes.json").write_text(json.dumps(nodes, indent=1) + "\n")
    for slug, recipes in out_recipes.items():
        recipes.sort(key=lambda r: (r["learn_skill"], r["name"]))
        (DATA / "recipes" / f"{slug}.json").write_text(json.dumps(
            {"profession": slug, "source": "wow-classic-items 2.0.1 (MIT)", "recipes": recipes},
            indent=1) + "\n")
        print(f"{slug}: {len(recipes)} recipes")
    print(f"{len(items)} items, {len(nodes)} gather nodes")


if __name__ == "__main__":
    main(sys.argv[1])
