"""Which NPCs sell each vendor reagent, where, and to which faction. Writes data/vendors.json.

    python tools/build_vendors.py [--cache DIR]

Uses open game-data dumps that are published for reuse, no site scraping:
  AzerothCore world database (GitHub)  npc_vendor, creature, creature_template, Russian NPC names
  Questie addon data (GitHub)          FactionTemplate and WorldMapArea tables of the Classic client

A spawn's zone comes from the zone rectangles of the world map; whether Alliance
and Horde can use the NPC comes from its faction template.

Output: {"2894": [{"npc": "Хозяин таверны Белм", "id": 1247, "zone": 1, "a": true, "h": false}, ...]}
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
AC = "https://raw.githubusercontent.com/azerothcore/azerothcore-wotlk/master/data/sql/base/db_world/{}.sql"
QUESTIE = ("https://raw.githubusercontent.com/Questie/Questie/master/"
           "ExternalScripts(DONOTINCLUDEINRELEASE)/DBC%20-%20WoW.tools/{}")
FACTION_CSV = "FactionTemplate.1.15.7.61124.csv"
WORLDMAP_CSV = "worldmaparea_classic.csv"
ALLIANCE = {469, 72, 47, 69, 54, 730, 890, 509}
HORDE = {67, 76, 68, 81, 530, 729, 889, 510}
CAPITALS = {1519, 1537, 1657, 1637, 1638, 1497}

_TOKEN = re.compile(r"'(?:[^'\\]|\\.)*'|NULL|-?[0-9.eE+-]+")


def fetch(url: str, cache: Path) -> str:
    path = cache / re.sub(r"[^A-Za-z0-9._-]", "_", url.rsplit("/", 1)[-1])
    if path.exists():
        return path.read_text(encoding="utf-8")
    r = httpx.get(url, timeout=300, follow_redirects=True)
    r.raise_for_status()
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text, encoding="utf-8")
    return r.text


def sql_rows(text: str):
    """Rows of a mysqldump INSERT ... VALUES (one row per line)."""
    for line in text.splitlines():
        if not line.startswith("("):
            continue
        out = []
        for tok in _TOKEN.findall(line.rstrip(",;")[1:-1]):
            if tok == "NULL":
                out.append(None)
            elif tok.startswith("'"):
                out.append(tok[1:-1].replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\"))
            else:
                out.append(float(tok) if any(ch in tok for ch in ".eE") else int(tok))
        yield out


def columns(text: str, table: str) -> dict[str, int]:
    block = text[text.index(f"CREATE TABLE `{table}`"):]
    block = block[:block.index(") ENGINE")]
    names = re.findall(r"^\s+`([^`]+)`", block, re.M)
    return {n: i for i, n in enumerate(names)}


def zone_boxes(text: str) -> list[tuple[float, int, int, float, float, float, float]]:
    boxes = []
    for r in csv.DictReader(io.StringIO(text)):
        area = int(r["AreaID"])
        if not area:
            continue                                     # whole continents
        left, right = float(r["LocLeft"]), float(r["LocRight"])
        top, bottom = float(r["LocTop"]), float(r["LocBottom"])
        size = abs(left - right) * abs(top - bottom)
        boxes.append((size, int(r["MapID"]), area, left, right, top, bottom))
    return sorted(boxes)                                 # smallest first: the most specific zone wins


def zone_of(boxes, map_id: int, x: float, y: float) -> int | None:
    for _, m, area, left, right, top, bottom in boxes:
        if m == map_id and right <= y <= left and bottom <= x <= top:
            return area
    return None


def reactions(text: str) -> dict[int, tuple[bool, bool]]:
    """Faction template -> (Alliance can trade, Horde can trade)."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        enemy = int(r["EnemyGroup"])
        enemies = {int(r[f"Enemies_{i}"]) for i in range(8)}
        a = not (enemy & 0b011) and not (enemies & ALLIANCE)
        h = not (enemy & 0b101) and not (enemies & HORDE)
        out[int(r["ID"])] = (a, h)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=Path, default=Path("/tmp/vendor-sources"))
    args = ap.parse_args()

    items = json.loads((DATA / "items.json").read_text())
    wanted = {i["id"] for i in items if i.get("vendor_buy_price")}

    nv = fetch(AC.format("npc_vendor"), args.cache)
    c = columns(nv, "npc_vendor")
    sellers: dict[int, set[int]] = {}
    for r in sql_rows(nv):
        if r[c["item"]] in wanted and not r[c["ExtendedCost"]]:
            sellers.setdefault(r[c["item"]], set()).add(r[c["entry"]])
    npcs = set().union(*sellers.values()) if sellers else set()

    ct = fetch(AC.format("creature_template"), args.cache)
    c = columns(ct, "creature_template")
    templates = {r[c["entry"]]: (r[c["name"]], r[c["faction"]]) for r in sql_rows(ct) if r[c["entry"]] in npcs}

    loc = fetch(AC.format("creature_template_locale"), args.cache)
    c = columns(loc, "creature_template_locale")
    names_ru = {r[c["entry"]]: r[c["Name"]] for r in sql_rows(loc)
                if r[c["locale"]] == "ruRU" and r[c["entry"]] in npcs and r[c["Name"]]}

    boxes = zone_boxes(fetch(QUESTIE.format(WORLDMAP_CSV), args.cache))
    cr = fetch(AC.format("creature"), args.cache)
    c = columns(cr, "creature")
    zones: dict[int, int] = {}
    for r in sql_rows(cr):
        npc = r[c["id1"]]
        if npc in npcs and npc not in zones and r[c["map"]] in (0, 1):
            z = zone_of(boxes, r[c["map"]], r[c["position_x"]], r[c["position_y"]])
            if z:
                zones[npc] = z

    react = reactions(fetch(QUESTIE.format(FACTION_CSV), args.cache))
    result: dict[str, list[dict]] = {}
    for item in sorted(wanted):
        rows = []
        for npc in sellers.get(item, ()):
            if npc not in zones or npc not in templates:
                continue                                 # not spawned in the old world (or not at all)
            name, faction = templates[npc]
            a, h = react.get(faction, (True, True))
            if not (a or h):
                continue
            rows.append({"npc": names_ru.get(npc, name), "id": npc, "zone": zones[npc], "a": a, "h": h})
        rows.sort(key=lambda v: (v["zone"] not in CAPITALS, v["zone"], v["npc"]))
        result[str(item)] = rows
    path = DATA / "vendors.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=0) + "\n")
    found = sum(1 for v in result.values() if v)
    print(f"wrote {path}: {found} of {len(wanted)} items have vendors")
    for item, rows in result.items():
        if not rows:
            print(f"  no vendor found for {item}")


if __name__ == "__main__":
    main()
