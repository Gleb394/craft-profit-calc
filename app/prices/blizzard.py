"""WoW Forever auction prices from Blizzard's Battle.net Game Data API.

Forever has no realms. Auction houses hang off a *ruleset* instead, in the
`dynamic-forever-{region}` namespace:

    GET /data/wow/ruleset/{ruleset}/auctions/                    house index
    GET /data/wow/ruleset/{ruleset}/auctions/{house}             item auctions
    GET /data/wow/ruleset/{ruleset}/auctions/{house}/commodities stackable goods

This API is undocumented for Forever and has changed during the season, so
the parsing here is tolerant: missing fields are skipped, not fatal.
A free client id/secret comes from https://develop.battle.net/access/clients.
"""
from __future__ import annotations

import gc
import json
import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.config import settings
from app.prices import MarketData, aggregate

log = logging.getLogger(__name__)

TOKEN_URL = "https://oauth.battle.net/token"

# House id -> (ruleset, faction). The API names houses only "Alliance", "Horde" or
# "Blackwater"; the rulesets come from players (Alliance 110 PvP, 111 Normal,
# 112 Hardcore, 119 RP, 123 RP-PvP) and the order the API lists the houses in,
# which runs in blocks: 110-112 Alliance, 113-115 Horde, 116-118 Blackwater for
# PvP/Normal/Hardcore, then 119-121 and 123-125 (A/H/B) for RP and RP-PvP.
HOUSES = {
    110: ("pvp", "alliance"), 111: ("normal", "alliance"), 112: ("hardcore", "alliance"),
    113: ("pvp", "horde"), 114: ("normal", "horde"), 115: ("hardcore", "horde"),
    116: ("pvp", "neutral"), 117: ("normal", "neutral"), 118: ("hardcore", "neutral"),
    119: ("rp", "alliance"), 120: ("rp", "horde"), 121: ("rp", "neutral"),
    123: ("rp_pvp", "alliance"), 124: ("rp_pvp", "horde"), 125: ("rp_pvp", "neutral"),
}
RULESET_EN = {"pvp": "PvP", "normal": "Normal", "hardcore": "Hardcore", "rp": "RP", "rp_pvp": "RP-PvP"}


class BlizzardForeverSource:
    name = "blizzard"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.region = settings.region
        self.ruleset = settings.ruleset
        self.base = f"https://{self.region}.api.blizzard.com"
        self.namespace = f"dynamic-forever-{self.region}"
        self.client = client or httpx.Client(timeout=120, headers={"User-Agent": "craft-profit-calc/1.0"})
        self._token: str | None = None
        self._token_expires = 0.0
        self._last_modified: dict[str, str] = {}
        self.checked: list[str] = []   # market ids looked at in the current run

    # -- auth
    def _auth(self) -> dict[str, str]:
        if not (settings.blizzard_client_id and settings.blizzard_client_secret):
            raise RuntimeError("BLIZZARD_CLIENT_ID / BLIZZARD_CLIENT_SECRET are not set")
        if not self._token or time.time() > self._token_expires - 60:
            r = self.client.post(TOKEN_URL, data={"grant_type": "client_credentials"},
                                 auth=(settings.blizzard_client_id, settings.blizzard_client_secret))
            r.raise_for_status()
            body = r.json()
            self._token = body["access_token"]
            self._token_expires = time.time() + int(body.get("expires_in", 3600))
        return {"Authorization": f"Bearer {self._token}"}

    def _get(self, path: str, conditional: bool = False, namespace: str | None = None,
             locale: str = "en_US") -> httpx.Response:
        headers = self._auth()
        if conditional and path in self._last_modified:
            headers["If-Modified-Since"] = self._last_modified[path]
        for attempt in range(4):
            r = self.client.get(self.base + path, headers=headers,
                                params={"namespace": namespace or self.namespace, "locale": locale})
            if r.status_code == 429 or r.status_code >= 500:
                wait = int(r.headers.get("Retry-After", 5 * (attempt + 1)))
                log.warning("%s -> %s, retrying in %ss", path, r.status_code, wait)
                time.sleep(wait)
                continue
            if conditional and r.status_code == 200 and "Last-Modified" in r.headers:
                self._last_modified[path] = r.headers["Last-Modified"]
            return r
        return r

    # -- localized item names
    def item_names(self, item_ids: list[int], locale: str = "ru_RU") -> dict[int, str]:
        """Item names in another language, e.g. Russian for the Russian game client.

        Tries Forever's own static namespace first, then Classic Era's, because
        the Forever item endpoint is missing many items.
        """
        namespaces = [f"static-forever-{self.region}", f"static-classic1x-{self.region}"]
        names: dict[int, str] = {}
        for item_id in item_ids:
            for ns in namespaces:
                try:
                    r = self._get(f"/data/wow/item/{item_id}", namespace=ns, locale=locale)
                except httpx.HTTPError as e:
                    log.warning("item %s name: %s", item_id, e)
                    break
                if r.status_code == 200:
                    name = r.json().get("name")
                    if isinstance(name, dict):
                        name = name.get(locale)
                    if name:
                        names[item_id] = str(name)
                        break
            time.sleep(0.02)  # stay far below the 100 requests/second limit
        return names

    # -- houses
    def houses(self) -> list[tuple[int, str]]:
        r = self._get(f"/data/wow/ruleset/{self.ruleset}/auctions/")
        if r.status_code == 404:  # older behaviour: no trailing slash
            r = self._get(f"/data/wow/ruleset/{self.ruleset}/auctions")
        r.raise_for_status()
        body = r.json()
        entries = body.get("auctions") or body.get("houses") or body.get("auction_houses") or []
        out = []
        for e in entries:
            hid = e.get("id")
            if hid is None:
                continue
            name = e.get("name") or f"House {hid}"
            if isinstance(name, dict):
                name = name.get("en_US") or next(iter(name.values()), f"House {hid}")
            out.append((int(hid), str(name)))
        return out

    @staticmethod
    def classify(house_id: int, name: str) -> tuple[str | None, str | None]:
        ruleset, faction = HOUSES.get(house_id, (None, None))
        lowered = name.lower()
        for key, fac in (("alliance", "alliance"), ("альянс", "alliance"), ("horde", "horde"),
                         ("орда", "horde"), ("blackwater", "neutral"), ("neutral", "neutral")):
            if key in lowered:
                faction = fac
                break
        return ruleset, faction

    @classmethod
    def label(cls, house_id: int, name: str) -> str:
        ruleset, _ = cls.classify(house_id, name)
        return f"{name} ({RULESET_EN[ruleset]})" if ruleset else name

    @staticmethod
    def cut_for(name: str) -> float:
        lowered = name.lower()
        neutral = "blackwater" in lowered or "neutral" in lowered
        return settings.neutral_ah_cut if neutral else settings.ah_cut

    # -- listings
    @staticmethod
    def parse_auctions(body: dict) -> list[tuple[int, int, int]]:
        listings = []
        for a in body.get("auctions") or []:
            item = (a.get("item") or {}).get("id")
            qty = int(a.get("quantity") or 1)
            if item is None:
                continue
            if a.get("unit_price"):
                unit = int(a["unit_price"])
            elif a.get("buyout"):
                unit = int(a["buyout"]) // qty
            else:
                continue  # bid-only
            listings.append((int(item), unit, qty))
        return listings

    def _house_listings(self, house_id: int) -> tuple[list[tuple[int, int, int]], datetime | None, bool]:
        listings: list[tuple[int, int, int]] = []
        taken_at = None
        changed = False
        for suffix in ("", "/commodities"):
            path = f"/data/wow/ruleset/{self.ruleset}/auctions/{house_id}{suffix}"
            r = self._get(path, conditional=True)
            if r.status_code in (304, 404):
                continue
            r.raise_for_status()
            changed = True
            if "Last-Modified" in r.headers:
                try:
                    taken_at = parsedate_to_datetime(r.headers["Last-Modified"])
                except (TypeError, ValueError):
                    pass
            body = json.loads(r.content)
            del r
            listings.extend(self.parse_auctions(body))
            del body
        return listings, taken_at, changed

    def iter_markets(self, keep_items: set[int] | None = None, first: list[str] | None = None):
        """Yield one MarketData per changed house, one at a time, so only one house's
        listings are in memory. Houses in `first` (market ids users chose) go first.
        Unchanged houses (HTTP 304) cost one small request and are skipped."""
        houses = self.houses()
        if settings.houses:
            houses = [h for h in houses if h[0] in settings.houses]
        order = {m: n for n, m in enumerate(first or [])}
        houses.sort(key=lambda h: order.get(f"{self.region}-{h[0]}", len(order)))
        for hid, name in houses:
            market_id = f"{self.region}-{hid}"
            self.checked.append(market_id)
            try:
                listings, taken_at, changed = self._house_listings(hid)
            except httpx.HTTPError as e:
                log.error("house %s failed: %s", hid, e)
                continue
            if not changed:
                continue
            if keep_items is not None:
                listings = [x for x in listings if x[0] in keep_items]
            ruleset, faction = self.classify(hid, name)
            data = MarketData(
                market_id=market_id, region=self.region, house_id=hid, ruleset=ruleset, faction=faction,
                name=f"{self.region.upper()} {self.label(hid, name)}", source=self.name,
                prices=aggregate(listings), ah_cut=self.cut_for(name),
                taken_at=taken_at or datetime.now(timezone.utc))
            del listings
            yield data
            del data
            gc.collect()

    def fetch(self) -> list[MarketData]:
        self.checked = []
        return list(self.iter_markets())
