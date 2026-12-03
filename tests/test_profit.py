"""Profit maths checked by hand on small made-up catalogs."""
from datetime import datetime, timedelta, timezone

import pytest

from app import popularity
from app.calc.profit import Calculator, Catalog, MarketView, Profile, select
from app.prices import aggregate
from app.prices.csv_import import parse_auctionator, parse_csv, parse_money

PEACEBLOOM, SILVERLEAF, EMPTY_VIAL, MINOR_HEAL = 2447, 765, 3371, 118
BRIARTHORN, BRUISEWEED, LEADED_VIAL, HEAL, LESSER_HEAL = 2450, 2453, 3372, 929, 858


def catalog() -> Catalog:
    items = [
        {"id": PEACEBLOOM, "name": "Peacebloom", "vendor_buy_price": None, "vendor_sell_price": 1},
        {"id": SILVERLEAF, "name": "Silverleaf", "vendor_buy_price": None, "vendor_sell_price": 1},
        {"id": EMPTY_VIAL, "name": "Empty Vial", "vendor_buy_price": 4, "vendor_sell_price": 1},
        {"id": LEADED_VIAL, "name": "Leaded Vial", "vendor_buy_price": 40, "vendor_sell_price": 10},
        {"id": MINOR_HEAL, "name": "Minor Healing Potion", "vendor_buy_price": None, "vendor_sell_price": 5},
        {"id": LESSER_HEAL, "name": "Lesser Healing Potion", "vendor_buy_price": None, "vendor_sell_price": 20},
        {"id": HEAL, "name": "Healing Potion", "vendor_buy_price": None, "vendor_sell_price": 100},
        {"id": BRIARTHORN, "name": "Briarthorn", "vendor_buy_price": None, "vendor_sell_price": 5},
        {"id": BRUISEWEED, "name": "Bruiseweed", "vendor_buy_price": None, "vendor_sell_price": 10},
    ]

    def rec(rid, name, product, learn, reagents, qmin=1, qmax=1):
        return {"id": rid, "profession_id": "alchemy", "name": name, "product_item_id": product,
                "product_qty_min": qmin, "product_qty_max": qmax, "learn_skill": learn,
                "yellow_at": learn + 25, "green_at": learn + 40, "grey_at": learn + 55,
                "colors_estimated": True, "source": "trainer"}, [
            {"recipe_id": rid, "item_id": i, "qty": q} for i, q in reagents]

    recs = [
        rec("alchemy-118", "Minor Healing Potion", MINOR_HEAL, 1, [(PEACEBLOOM, 1), (SILVERLEAF, 1), (EMPTY_VIAL, 1)]),
        rec("alchemy-858", "Lesser Healing Potion", LESSER_HEAL, 55, [(MINOR_HEAL, 2), (BRIARTHORN, 1)]),
        rec("alchemy-929", "Healing Potion", HEAL, 110, [(BRUISEWEED, 1), (BRIARTHORN, 1), (LEADED_VIAL, 1)], 1, 3),
    ]
    return Catalog.from_rows({
        "professions": [{"id": "alchemy", "name": "Alchemy", "kind": "crafting"},
                        {"id": "herbalism", "name": "Herbalism", "kind": "gathering"}],
        "items": items,
        "recipes": [r for r, _ in recs],
        "reagents": [x for _, rs in recs for x in rs],
        "nodes": [{"item_id": PEACEBLOOM, "profession_id": "herbalism", "skill_required": 1},
                  {"item_id": SILVERLEAF, "profession_id": "herbalism", "skill_required": 1},
                  {"item_id": BRIARTHORN, "profession_id": "herbalism", "skill_required": 70},
                  {"item_id": BRUISEWEED, "profession_id": "herbalism", "skill_required": 100}],
    })


PRICES = {PEACEBLOOM: 20, SILVERLEAF: 15, MINOR_HEAL: 100, LESSER_HEAL: 400,
          BRIARTHORN: 60, BRUISEWEED: 300, HEAL: 900, EMPTY_VIAL: 50}


def calc(skills, gathered_free=True, prices=PRICES, pop=None):
    return Calculator(catalog(), MarketView(prices=dict(prices), popularity=pop or {}, ah_cut=0.05),
                      Profile(skills=skills, gathered_free=gathered_free))


def test_buy_everything_minor_healing():
    c = calc({"alchemy": 50})
    d = c.evaluate(c.cat.recipes["alchemy-118"])
    # 20 + 15 + vendor vial 4 (cheaper than AH 50)
    assert d.cost == 39
    assert [line.cost.method for line in d.reagents] == ["ah", "ah", "vendor"]
    assert d.gross == 100 and d.cut == 5 and d.profit == 56
    assert d.margin == pytest.approx(56 / 39)


def test_gathered_herbs_are_free_or_valued_at_ah():
    free = calc({"alchemy": 50, "herbalism": 117}).evaluate(catalog().recipes["alchemy-118"])
    assert free.cost == 4 and free.profit == 91
    paid = calc({"alchemy": 50, "herbalism": 117}, gathered_free=False).evaluate(catalog().recipes["alchemy-118"])
    assert paid.cost == 39
    assert {line.cost.method for line in paid.reagents if line.item_id != EMPTY_VIAL} == {"gather"}


def test_crafting_a_reagent_beats_buying_it():
    # Lesser Healing needs 2 Minor Healing (AH 100 each); crafting one costs 39
    c = calc({"alchemy": 88})
    d = c.evaluate(c.cat.recipes["alchemy-858"])
    minor = next(line for line in d.reagents if line.item_id == MINOR_HEAL)
    assert minor.cost.method == "craft" and minor.cost.unit == 39
    assert d.cost == 2 * 39 + 60
    assert d.profit == 400 - 20 - 138


def test_skill_gates_recipes_and_average_quantity():
    low = calc({"alchemy": 88})
    assert "alchemy-929" not in {d.recipe.id for d in low.deals()}
    high = calc({"alchemy": 120})
    d = high.evaluate(high.cat.recipes["alchemy-929"])
    assert d.qty == 2 and d.gross == 1800 and d.cut == 90
    assert d.cost == 300 + 60 + 40
    assert d.color == "orange"


def test_unpriced_product_falls_back_to_vendor():
    prices = {k: v for k, v in PRICES.items() if k != MINOR_HEAL}
    c = calc({"alchemy": 50}, prices=prices)
    d = c.evaluate(c.cat.recipes["alchemy-118"])
    assert d.sold_on == "vendor" and d.cut == 0 and d.gross == 5


def test_missing_reagent_price_skips_recipe():
    prices = {k: v for k, v in PRICES.items() if k != SILVERLEAF}
    c = calc({"alchemy": 50}, prices=prices)
    assert c.evaluate(c.cat.recipes["alchemy-118"]) is None


def test_popular_first_then_profit():
    c = calc({"alchemy": 88}, pop={MINOR_HEAL: 0.9, LESSER_HEAL: 0.2})
    rows = select(c, "a", "p")
    assert [d.recipe.id for d in rows] == ["alchemy-118", "alchemy-858"]
    rows = select(c, "a", "f")
    assert [d.recipe.id for d in rows] == ["alchemy-858", "alchemy-118"]


def test_gather_and_sell_raw():
    # Briarthorn sells for 60 (57 after cut); in Lesser Healing it is worth 380 - 78 = 302, so keep crafting.
    c = calc({"alchemy": 88, "herbalism": 117})
    raw = {g.item_id: g for g in c.gather_deals()}
    assert BRIARTHORN not in raw
    # Bruiseweed: no recipe the user can craft uses it -> sell raw
    assert raw[BRUISEWEED].ah_net == 285 and raw[BRUISEWEED].craft_value is None


def test_aggregate_percentiles():
    out = {p.item_id: p for p in aggregate([(1, 10, 5), (1, 20, 10), (1, 1000, 5), (2, 0, 3)])}
    assert set(out) == {1}
    p = out[1]
    assert (p.min_buyout, p.p25_buyout, p.median_buyout, p.quantity) == (10, 10, 20, 20)


def test_money_and_csv():
    assert parse_money("1g 2s 3c") == 10203
    assert parse_money("25s") == 2500
    assert parse_money("1.5g") == 15000
    assert parse_money("777") == 777
    listings, problems = parse_csv("item;price;quantity\nPeacebloom;12s;40\n13446;1g;2\nNope;1s;1\n",
                                   {"peacebloom": PEACEBLOOM})
    assert listings == [(PEACEBLOOM, 1200, 40), (13446, 10000, 2)]
    assert len(problems) == 1


def test_auctionator_parse():
    lua = 'AUCTIONATOR_PRICE_DATABASE = {["Forever"] = {["2447"] = {["l"] = {}, ["m"] = 1234, ["h"] = {}},}}'
    assert parse_auctionator(lua) == [(2447, 1234, 1)]


def test_popularity_counts_drops_without_price_fall():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    times = [t0 + timedelta(days=i) for i in range(8)]
    # item 1: 10 sold every day at a steady price; item 2: always listed, never sold;
    # item 3: seen in one scan only
    hist = {1: [(i, 100, 100 - 10 * i) for i in range(8)],
            2: [(i, 50, 5) for i in range(8)],
            3: [(7, 50, 5)]}
    rows = {r[0]: r for r in popularity.compute(times, hist)}
    assert rows[1][1] == 10.0 and rows[1][2] == 1.0
    assert rows[1][3] == pytest.approx(1.0)
    assert rows[2][1] == 0 and rows[2][3] == pytest.approx(0.3)
    assert rows[3][3] < popularity.SLOW_SELLER


def test_popularity_ignores_drops_when_price_falls():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    times = [t0, t0 + timedelta(hours=1)]
    rows = popularity.compute(times, {1: [(0, 100, 10), (1, 50, 2)]})
    assert rows[0][1] == 0
