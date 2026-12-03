"""Blizzard source against a fake API (shapes from the Forever API notes)."""
from dataclasses import replace

import httpx

from app.prices import blizzard
from app.prices.blizzard import BlizzardForeverSource


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if request.url.host == "oauth.battle.net":
        return httpx.Response(200, json={"access_token": "t", "expires_in": 86399})
    assert request.headers["Authorization"] == "Bearer t"
    if path.startswith("/data/wow/item/"):
        assert request.url.params["locale"] == "ru_RU"
        if path == "/data/wow/item/2447" and request.url.params["namespace"] == "static-classic1x-eu":
            return httpx.Response(200, json={"id": 2447, "name": "Мироцвет"})
        return httpx.Response(404, json={})
    assert request.url.params["namespace"] == "dynamic-forever-eu"
    if path == "/data/wow/ruleset/2/auctions/":
        return httpx.Response(200, json={"auctions": [
            {"id": 111, "name": "Alliance Auction House"},
            {"id": 113, "name": {"en_US": "Blackwater Auction House"}},
        ]})
    if path == "/data/wow/ruleset/2/auctions/111":
        return httpx.Response(200, headers={"Last-Modified": "Thu, 03 Dec 2026 19:00:00 GMT"}, json={"auctions": [
            {"id": 1, "item": {"id": 13446}, "buyout": 30000, "quantity": 3},
            {"id": 2, "item": {"id": 13446}, "bid": 5000, "quantity": 1},   # bid only: skipped
        ]})
    if path == "/data/wow/ruleset/2/auctions/111/commodities":
        return httpx.Response(200, json={"auctions": [
            {"id": 3, "item": {"id": 2447}, "unit_price": 25, "quantity": 200}]})
    if path == "/data/wow/ruleset/2/auctions/113":
        return httpx.Response(200, json={})   # house without an auctions field
    return httpx.Response(404, json={})


def test_fetch(monkeypatch):
    monkeypatch.setattr(blizzard, "settings", replace(
        blizzard.settings, blizzard_client_id="id", blizzard_client_secret="secret",
        region="eu", ruleset=2, houses=[]))
    src = BlizzardForeverSource(client=httpx.Client(transport=httpx.MockTransport(handler)))
    out = {m.market_id: m for m in src.fetch()}
    assert set(out) == {"eu-111", "eu-113"}
    alliance = out["eu-111"]
    assert alliance.name == "EU Alliance Auction House (Normal)"
    assert alliance.ah_cut == 0.05 and out["eu-113"].ah_cut == 0.15
    prices = {p.item_id: p for p in alliance.prices}
    assert prices[13446].min_buyout == 10000 and prices[13446].quantity == 3
    assert prices[2447].min_buyout == 25 and prices[2447].quantity == 200
    assert alliance.taken_at.year == 2026


def test_russian_item_names(monkeypatch):
    monkeypatch.setattr(blizzard, "settings", replace(
        blizzard.settings, blizzard_client_id="id", blizzard_client_secret="secret", region="eu"))
    src = BlizzardForeverSource(client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert src.item_names([2447, 999999]) == {2447: "Мироцвет"}


def test_house_classification():
    c = BlizzardForeverSource.classify
    assert c(110, "Alliance") == ("pvp", "alliance")
    assert c(113, "Horde") == ("pvp", "horde")
    assert c(116, "Blackwater") == ("pvp", "neutral")
    assert c(124, "Horde") == ("rp_pvp", "horde")
    assert c(999, "Horde") == (None, "horde")
