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
    assert "Profit" in card and "Reagent cost" in card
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
