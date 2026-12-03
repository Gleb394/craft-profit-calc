"""Database access: one connection pool, schema setup, seed loading and queries."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings
from app.prices import ItemPrice

log = logging.getLogger(__name__)
_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(settings.database_url, min_size=1, max_size=5,
                               kwargs={"row_factory": dict_row}, open=True)
        _pool.wait(timeout=60)
    return _pool


def init_schema() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with pool().connection() as conn:
        conn.execute(sql)


def prepare() -> None:
    """Schema + seed, under a lock so the bot and scraper can start together."""
    with pool().connection() as lock:
        lock.execute("SELECT pg_advisory_lock(7342001)")
        try:
            init_schema()
            load_seed()
        finally:
            lock.execute("SELECT pg_advisory_unlock(7342001)")


# ---------------------------------------------------------------- seed data

def load_seed(data_dir: Path | None = None) -> dict[str, int]:
    """Upsert professions, items, recipes and gather nodes from data/."""
    data_dir = data_dir or settings.data_dir
    professions = json.loads((data_dir / "professions.json").read_text())
    items = json.loads((data_dir / "items.json").read_text())
    nodes = json.loads((data_dir / "gather_nodes.json").read_text())
    recipes = []
    for f in sorted((data_dir / "recipes").glob("*.json")):
        recipes.extend((json.loads(f.read_text())["profession"], r)
                       for r in json.loads(f.read_text())["recipes"])

    names_ru_file = data_dir / "names_ru.json"
    if names_ru_file.exists():   # saved Russian names: fallback when the API can't be reached
        names_ru = {int(k): v for k, v in json.loads(names_ru_file.read_text()).items()}
        items = [{**i, "name_ru": i.get("name_ru") or names_ru.get(i["id"])} for i in items]
    with pool().connection() as conn, conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO profession (id, name, kind) VALUES (%(id)s, %(name)s, %(kind)s)
               ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, kind = EXCLUDED.kind""",
            professions)
        cur.executemany(
            """INSERT INTO item (id, name, name_ru, vendor_buy_price, vendor_sell_price)
               VALUES (%(id)s, %(name)s, %(name_ru)s, %(vendor_buy_price)s, %(vendor_sell_price)s)
               ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name,
                 name_ru = COALESCE(EXCLUDED.name_ru, item.name_ru),
                 vendor_buy_price = EXCLUDED.vendor_buy_price,
                 vendor_sell_price = EXCLUDED.vendor_sell_price""",
            [{"name_ru": None, **i} for i in items])
        for prof, r in recipes:
            cur.execute(
                """INSERT INTO recipe (id, profession_id, name, product_item_id, product_qty_min,
                     product_qty_max, learn_skill, yellow_at, green_at, grey_at, colors_estimated, source)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name,
                     product_item_id = EXCLUDED.product_item_id,
                     product_qty_min = EXCLUDED.product_qty_min,
                     product_qty_max = EXCLUDED.product_qty_max,
                     learn_skill = EXCLUDED.learn_skill, yellow_at = EXCLUDED.yellow_at,
                     green_at = EXCLUDED.green_at, grey_at = EXCLUDED.grey_at,
                     colors_estimated = EXCLUDED.colors_estimated, source = EXCLUDED.source""",
                (r["id"], prof, r["name"], r["product_item_id"], r["product_qty_min"],
                 r["product_qty_max"], r["learn_skill"], r["yellow_at"], r["green_at"],
                 r["grey_at"], r.get("colors_estimated", True), r.get("source", "trainer")))
            cur.execute("DELETE FROM recipe_reagent WHERE recipe_id = %s", (r["id"],))
            cur.executemany(
                "INSERT INTO recipe_reagent (recipe_id, item_id, qty) VALUES (%s, %s, %s)",
                [(r["id"], x["item_id"], x["qty"]) for x in r["reagents"]])
        cur.executemany(
            """INSERT INTO gather_node (item_id, profession_id, skill_required)
               VALUES (%(item_id)s, %(profession)s, %(skill_required)s)
               ON CONFLICT (item_id, profession_id) DO UPDATE
               SET skill_required = EXCLUDED.skill_required""",
            nodes)
    counts = {"professions": len(professions), "items": len(items),
              "recipes": len(recipes), "gather_nodes": len(nodes)}
    log.info("seed loaded: %s", counts)
    return counts


def fetch_catalog_rows() -> dict[str, list[dict]]:
    with pool().connection() as conn:
        return {
            "professions": conn.execute("SELECT * FROM profession ORDER BY kind, name").fetchall(),
            "items": conn.execute("SELECT * FROM item").fetchall(),
            "recipes": conn.execute("SELECT * FROM recipe").fetchall(),
            "reagents": conn.execute("SELECT * FROM recipe_reagent").fetchall(),
            "nodes": conn.execute("SELECT * FROM gather_node").fetchall(),
        }


def item_name_index() -> dict[str, int]:
    """Lower-cased English and Russian item names -> item id (for imports)."""
    with pool().connection() as conn:
        rows = conn.execute("SELECT id, name, name_ru FROM item").fetchall()
    index = {r["name"].lower(): r["id"] for r in rows}
    index.update({r["name_ru"].lower(): r["id"] for r in rows if r["name_ru"]})
    return index


def names_ru() -> dict[int, str]:
    with pool().connection() as conn:
        return {r["id"]: r["name_ru"] for r in
                conn.execute("SELECT id, name_ru FROM item WHERE name_ru IS NOT NULL ORDER BY id")}


def items_missing_ru() -> list[int]:
    with pool().connection() as conn:
        return [r["id"] for r in conn.execute("SELECT id FROM item WHERE name_ru IS NULL ORDER BY id")]


def set_names_ru(names: dict[int, str]) -> None:
    with pool().connection() as conn, conn.cursor() as cur:
        cur.executemany("UPDATE item SET name_ru = %s WHERE id = %s", [(n, i) for i, n in names.items()])


# ---------------------------------------------------------------- markets & prices

def upsert_market(market_id: str, region: str, house_id: int | None, name: str, ah_cut: float,
                  ruleset: str | None = None, faction: str | None = None) -> None:
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO market (id, region, house_id, name, ah_cut, ruleset, faction)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, ah_cut = EXCLUDED.ah_cut,
                 ruleset = COALESCE(EXCLUDED.ruleset, market.ruleset),
                 faction = COALESCE(EXCLUDED.faction, market.faction)""",
            (market_id, region, house_id, name, ah_cut, ruleset, faction))


def save_scrape(market_id: str, source: str, prices: Iterable[ItemPrice],
                taken_at: datetime | None = None) -> int:
    rows = list(prices)
    with pool().connection() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO scrape (market_id, taken_at, source, items) VALUES (%s, %s, %s, %s) RETURNING id",
            (market_id, taken_at or datetime.now(timezone.utc), source, len(rows)))
        scrape_id = cur.fetchone()["id"]
        with cur.copy("COPY price_snapshot (scrape_id, item_id, min_buyout, median_buyout, p25_buyout, quantity)"
                      " FROM STDIN") as copy:
            for p in rows:
                copy.write_row((scrape_id, p.item_id, p.min_buyout, p.median_buyout, p.p25_buyout, p.quantity))
    return scrape_id


def prune(keep_days: int) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    with pool().connection() as conn:
        return conn.execute("DELETE FROM scrape WHERE taken_at < %s", (cutoff,)).rowcount


def markets_with_data() -> list[dict]:
    with pool().connection() as conn:
        return conn.execute(
            """SELECT m.*, s.id AS scrape_id, s.taken_at FROM market m
               JOIN LATERAL (SELECT id, taken_at FROM scrape WHERE market_id = m.id
                             ORDER BY taken_at DESC LIMIT 1) s ON true
               ORDER BY m.id""").fetchall()


def market(market_id: str) -> dict | None:
    with pool().connection() as conn:
        return conn.execute("SELECT * FROM market WHERE id = %s", (market_id,)).fetchone()


def latest_scrape(market_id: str) -> dict | None:
    with pool().connection() as conn:
        return conn.execute(
            "SELECT * FROM scrape WHERE market_id = %s ORDER BY taken_at DESC LIMIT 1",
            (market_id,)).fetchone()


def market_prices(market_id: str, hours: int = 24) -> dict[int, dict]:
    """Per item: median over recent scans of each scan's low-quartile price.

    Uses scans from the last `hours` before the newest scan, so one odd scan
    doesn't move the price much and one cheap listing doesn't either.
    """
    with pool().connection() as conn:
        rows = conn.execute(
            """WITH last AS (SELECT max(taken_at) AS t FROM scrape WHERE market_id = %(m)s),
                    recent AS (SELECT s.id, s.taken_at FROM scrape s, last
                               WHERE s.market_id = %(m)s AND s.taken_at > last.t - make_interval(hours => %(h)s))
               SELECT p.item_id,
                      percentile_cont(0.5) WITHIN GROUP (ORDER BY p.p25_buyout)::bigint AS price,
                      (array_agg(p.min_buyout ORDER BY r.taken_at DESC))[1] AS min_buyout,
                      (array_agg(p.quantity ORDER BY r.taken_at DESC))[1] AS quantity,
                      max(r.taken_at) AS seen_at
               FROM price_snapshot p JOIN recent r ON r.id = p.scrape_id
               GROUP BY p.item_id""",
            {"m": market_id, "h": hours}).fetchall()
    return {r["item_id"]: r for r in rows}


def snapshot_history(market_id: str, days: int = 7) -> tuple[list[datetime], dict[int, list]]:
    """Scan times and, per item, (scrape index, min_buyout, quantity) over the window."""
    with pool().connection() as conn:
        scrapes = conn.execute(
            """SELECT id, taken_at FROM scrape WHERE market_id = %s
               AND taken_at > now() - make_interval(days => %s) ORDER BY taken_at""",
            (market_id, days)).fetchall()
        if not scrapes:
            return [], {}
        index = {s["id"]: i for i, s in enumerate(scrapes)}
        rows = conn.execute(
            "SELECT scrape_id, item_id, min_buyout, quantity FROM price_snapshot WHERE scrape_id = ANY(%s)",
            (list(index),)).fetchall()
    hist: dict[int, list] = {}
    for r in rows:
        hist.setdefault(r["item_id"], []).append((index[r["scrape_id"]], r["min_buyout"], r["quantity"]))
    for v in hist.values():
        v.sort()
    return [s["taken_at"] for s in scrapes], hist


def save_popularity(market_id: str, rows: list[tuple[int, float, float, float]]) -> None:
    with pool().connection() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM item_popularity WHERE market_id = %s", (market_id,))
        cur.executemany(
            """INSERT INTO item_popularity (market_id, item_id, sales_per_day, presence, score)
               VALUES (%s, %s, %s, %s, %s)""",
            [(market_id, *r) for r in rows])


def popularity(market_id: str) -> dict[int, dict]:
    with pool().connection() as conn:
        rows = conn.execute("SELECT * FROM item_popularity WHERE market_id = %s", (market_id,)).fetchall()
    return {r["item_id"]: r for r in rows}


# ---------------------------------------------------------------- users

def get_profile(uid: int) -> dict:
    with pool().connection() as conn:
        conn.execute("INSERT INTO user_profile (tg_user_id) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
        prof = conn.execute("SELECT * FROM user_profile WHERE tg_user_id = %s", (uid,)).fetchone()
        skills = conn.execute(
            "SELECT profession_id, skill FROM user_profession WHERE tg_user_id = %s", (uid,)).fetchall()
    prof["skills"] = {r["profession_id"]: r["skill"] for r in skills}
    return prof


def set_skill(uid: int, profession_id: str, skill: int) -> None:
    if not 0 <= skill <= 300:
        raise ValueError("skill must be between 0 and 300")
    get_profile(uid)
    with pool().connection() as conn:
        conn.execute(
            """INSERT INTO user_profession (tg_user_id, profession_id, skill) VALUES (%s, %s, %s)
               ON CONFLICT (tg_user_id, profession_id) DO UPDATE SET skill = EXCLUDED.skill""",
            (uid, profession_id, skill))


def remove_profession(uid: int, profession_id: str) -> None:
    with pool().connection() as conn:
        conn.execute("DELETE FROM user_profession WHERE tg_user_id = %s AND profession_id = %s",
                     (uid, profession_id))


_PROFILE_FIELDS = {"market_id", "gathered_free", "lang", "ruleset", "faction", "alerts_on", "alert_min_profit",
                   "alert_min_margin", "last_alert_scrape"}


def update_profile(uid: int, **fields) -> None:
    bad = set(fields) - _PROFILE_FIELDS
    if bad:
        raise ValueError(f"unknown fields {bad}")
    get_profile(uid)
    sets = ", ".join(f"{k} = %({k})s" for k in fields)
    with pool().connection() as conn:
        conn.execute(f"UPDATE user_profile SET {sets} WHERE tg_user_id = %(uid)s", {**fields, "uid": uid})


def alert_users() -> list[dict]:
    with pool().connection() as conn:
        users = conn.execute("SELECT tg_user_id FROM user_profile WHERE alerts_on").fetchall()
    return [get_profile(u["tg_user_id"]) for u in users]
