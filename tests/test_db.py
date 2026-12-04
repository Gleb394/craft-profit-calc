"""End to end against a real Postgres. Runs only when TEST_DATABASE_URL is set."""
import os

import pytest

pytestmark = pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set")


@pytest.fixture(scope="module")
def app_db():
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    from app import config, db
    object.__setattr__(config.settings, "database_url", os.environ["TEST_DATABASE_URL"])
    with db.pool().connection() as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
    db.prepare()
    return db


def test_seed_and_deals(app_db):
    from app import service
    from app.prices.csv_import import market_data_from_text
    from app.scraper import store

    db = app_db
    with db.pool().connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM recipe").fetchone()["n"] > 1000
        names = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM item")}
    csv = ("item,price,quantity\n"
           "Peacebloom,10s,500\nSilverleaf,8s,400\nBriarthorn,40s,300\nBruiseweed,90s,100\n"
           "Kingsblood,1g 10s,80\nLiferoot,1g,90\nStranglekelp,30s,50\nMageroyal,20s,200\n"
           "Minor Healing Potion,40s,60\nLesser Healing Potion,1g 10s,30\nHealing Potion,3g,20\n"
           "Elixir of Fortitude,4g,10\nGreater Healing Potion,6g,15\n")
    data, problems = market_data_from_text(csv, "eu-111.csv", names)
    assert problems == []
    scrape_id = store(data)
    assert scrape_id > 0

    uid = 4242
    db.set_skill(uid, "alchemy", 88)
    db.set_skill(uid, "herbalism", 117)
    profile = db.get_profile(uid)
    rows, meta = service.results(profile, "a", "p")
    assert meta["market_id"] == "eu-111"
    names_found = [d.recipe.name for d in rows]
    assert "Minor Healing Potion" in names_found and "Lesser Healing Potion" in names_found
    assert all(d.profit > 0 and d.recipe.learn <= 88 for d in rows)
    assert all(d.recipe.profession == "alchemy" for d in rows)
    gather, _ = service.results(profile, "g", "f")
    assert all(g.ah_net > (g.craft_value or 0) for g in gather)
    with pytest.raises(ValueError):
        db.set_skill(uid, "alchemy", 301)


def test_bot_rendering(app_db):
    from app import service
    from app.bot import format as fmt
    from app.bot import menus
    from app.bot.handlers import router  # noqa: F401  (imports cleanly)

    profile = app_db.get_profile(4242)
    calc, meta = service.calculator(profile)
    for lang in ("ru", "en"):
        for filt in "acsg":
            for sort in "pfm":
                rows, _ = service.results(profile, filt, sort)
                markup = menus.deals(rows, filt, sort, 0, calc, lang)
                for row in markup.inline_keyboard:
                    for b in row:
                        assert len(b.callback_data.encode()) <= 64
                for n, d in enumerate(rows[:10], 1):
                    assert fmt.deal_line(n, d, calc, lang)
    rows, _ = service.results(profile, "a", "p")
    card = fmt.recipe_card(rows[0], calc, meta["seen_at"], "EU-111", "en")
    assert "Profit" in card and "Reagents:" in card
    card_ru = fmt.recipe_card(rows[0], calc, meta["seen_at"], "EU-111", "ru")
    assert "Прибыль" in card_ru and "Алхимия" in card_ru
    gather, _ = service.results(profile, "g", "f")
    if gather:
        assert "AH price" in fmt.gather_card(gather[0], calc, meta["seen_at"], "EU-111", "en")
    assert len(menus.keypad("leatherworking", 300, True, "ru").inline_keyboard) == 3


def test_russian_names(app_db):
    from app import service
    from app.bot.handlers import find_item, match_profession

    app_db.set_names_ru({2447: "Мироцвет", 118: "Слабое лечебное зелье"})
    assert app_db.item_name_index()["мироцвет"] == 2447
    assert find_item("мироц")["id"] == 2447
    service._catalog = None   # reload with the new names
    cat = service.catalog()
    assert cat.item_name(2447, "ru") == "Мироцвет" and cat.item_name(2447, "en") == "Peacebloom"
    assert cat.recipe_name(cat.recipes["alchemy-118"], "ru") == "Слабое лечебное зелье"
    assert match_profession("алхимия")["id"] == "alchemy"
    assert match_profession("травн")["id"] == "herbalism"
    app_db.load_seed()   # reseeding keeps the Russian names
    assert app_db.item_name_index()["мироцвет"] == 2447
    assert app_db.get_profile(999)["lang"] == "ru"


def test_market_follows_ruleset_and_faction(app_db):
    from datetime import datetime, timezone

    from app import service
    from app.bot.i18n import market_label
    from app.prices import ItemPrice, MarketData
    from app.scraper import store

    for hid, ruleset, faction in [(110, "pvp", "alliance"), (113, "pvp", "horde"), (111, "normal", "alliance")]:
        store(MarketData(market_id=f"eu-{hid}", region="eu", name="x", source="test", house_id=hid,
                         ruleset=ruleset, faction=faction,
                         prices=[ItemPrice(2447, 10, 10, 10, 5)], taken_at=datetime.now(timezone.utc)))
    uid = 5151
    profile = app_db.get_profile(uid)
    assert service.resolve_market(profile) == "eu-110"          # EU PvP Alliance by default
    app_db.update_profile(uid, faction="horde")
    assert service.resolve_market(app_db.get_profile(uid)) == "eu-113"
    app_db.update_profile(uid, ruleset="normal", faction="alliance")
    assert service.resolve_market(app_db.get_profile(uid)) == "eu-111"
    assert market_label(app_db.market("eu-113"), "ru") == "EU PvP · Орда"
    assert market_label(app_db.market("eu-116") or None, "ru") in ("цен пока нет",)


def test_popularity_sql_matches_python(app_db):
    from datetime import datetime, timedelta, timezone

    from app import popularity
    from app.prices import ItemPrice

    app_db.upsert_market("csv-pop", "manual", None, "pop", 0.05)
    t0 = datetime.now(timezone.utc) - timedelta(days=6.9)
    times, hist = [], {}
    for i in range(8):
        ts = t0 + timedelta(days=i * 0.98)
        rows = [ItemPrice(2447, 100, 100, 100, 100 - 10 * i)]          # 10 sold per scan
        if i < 3:
            rows.append(ItemPrice(765, 50, 50, 50, 5))                 # disappears after scan 2
        if i % 2 == 0:
            rows.append(ItemPrice(2450, 100 - i, 100, 100, 7))         # price falling
        sid = app_db.save_scrape("csv-pop", "test", rows, ts)
        times.append(ts)
        for p in rows:
            hist.setdefault(p.item_id, []).append((i, p.min_buyout, p.quantity))
    sql = sorted(popularity.from_totals(*app_db.popularity_totals("csv-pop")))
    py = sorted(popularity.compute(times, hist))
    assert sql == py


def test_scraper_skips_unchanged_houses(app_db, monkeypatch):
    from dataclasses import replace

    import httpx

    from app import scraper
    from app.prices import blizzard

    lm = "Thu, 03 Dec 2026 23:00:00 GMT"
    calls = {"full": 0}

    def handler(request):
        if request.url.host == "oauth.battle.net":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 86399})
        path = request.url.path
        if path.endswith("/auctions/"):
            return httpx.Response(200, json={"auctions": [{"id": 110, "name": "Alliance"}]})
        if request.headers.get("If-Modified-Since") == lm:
            return httpx.Response(304)
        if path.endswith("/110"):
            calls["full"] += 1
            return httpx.Response(200, headers={"Last-Modified": lm}, json={"auctions": [
                {"item": {"id": 2447}, "buyout": 300, "quantity": 3},
                {"item": {"id": 99999999}, "buyout": 5, "quantity": 1}]})   # not a recipe item: dropped
        return httpx.Response(404, json={})

    monkeypatch.setattr(blizzard, "settings", replace(
        blizzard.settings, blizzard_client_id="id", blizzard_client_secret="s", region="eu", ruleset=1, houses=[]))
    src = blizzard.BlizzardForeverSource(client=httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(scraper, "_sources", [src])
    with app_db.pool().connection() as conn:
        conn.execute("DELETE FROM scrape WHERE market_id = 'eu-110'")
    scraper.run_once()
    scraper.run_once()
    assert calls["full"] == 1
    with app_db.pool().connection() as conn:
        n = conn.execute("SELECT count(*) AS n FROM scrape WHERE market_id = 'eu-110'").fetchone()["n"]
        items = conn.execute("""SELECT array_agg(item_id) AS a FROM price_snapshot p JOIN scrape s ON s.id = p.scrape_id
                                WHERE s.market_id = 'eu-110'""").fetchone()["a"]
        checked = conn.execute("SELECT checked_at FROM market WHERE id = 'eu-110'").fetchone()["checked_at"]
    assert n == 1 and items == [2447] and checked is not None


def test_seed_reagents_complete(app_db):
    """Beer Basted Boar Ribs needs the rib AND Rhapsody Malt (sold by vendors)."""
    from app import service
    service._catalog = None
    cat = service.catalog()
    rec = cat.recipes["cooking-2888"]
    assert dict(rec.reagents) == {2886: 1, 2894: 1}
    assert cat.items[2894]["vendor_buy_price"] == 50


def test_vendor_card(app_db):
    """Rhapsody Malt: Russian name, vendor and AH price, who sells it and where, pricey warning."""
    from app import service
    from app.bot import format as fmt
    from app.calc.profit import Calculator, MarketView, Profile
    service._catalog = None
    cat = service.catalog()
    assert cat.sellers(2894, "alliance") and not cat.sellers(2894, "horde")
    rec = cat.recipes["cooking-2888"]
    prices = {2886: 10000, 2894: 300, rec.product: 30000}
    for faction in ("alliance", "horde"):
        calc = Calculator(cat, MarketView(prices=prices, popularity={}, faction=faction),
                          Profile(skills={"cooking": 25}))
        deal = calc.evaluate(rec)
        card = fmt.recipe_card(deal, calc, None, "EU PvP", "ru")
        assert "Болтливое пиво" in card and "Rhapsody" not in card
        assert "Кулинария · с" in card and "Выучить:" in card
        if faction == "alliance":
            assert "<b>торговец 50м</b>" in card and "аукцион 3с ⚠️ дорого на аукционе" in card
            assert "Белм (Дун Морог)" in card
        else:   # no Horde vendor sells it: buy on the AH
            assert "<b>аукцион 3с</b>" in card and "торговец 50м" not in card


def test_catalog_reloads_when_names_change(app_db):
    from app import service
    service._catalog = None
    cat = service.catalog()
    with app_db.pool().connection() as conn:
        conn.execute("UPDATE item SET name_ru = NULL WHERE id = 2894")
    service._catalog_checked = 0
    assert service.catalog() is not cat and "name_ru" in service.catalog().items[2894]
    assert not service.catalog().items[2894]["name_ru"]
