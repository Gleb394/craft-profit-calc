"""Profit calculator. Pure Python: no database, so it is easy to test.

For each recipe the user can craft:
  reagent cost  = per reagent, the cheapest of AH, vendor, crafting it, gathering it
  sale          = AH price x average quantity made (vendor price if it isn't on the AH)
  AH cut        = ah_cut (5%, or 15% at a neutral house) of the sale + deposit
  profit        = sale - AH cut - reagent cost;  margin = profit / reagent cost
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.popularity import SLOW_SELLER

PRIMARY_KINDS = ("crafting", "gathering")
FILTERS = {"a": "All", "c": "Craft & sell", "s": "Skill-ups", "g": "Gather & sell"}
SORTS = {"p": "Popular", "f": "Profit", "m": "Profit %"}


@dataclass(frozen=True)
class Recipe:
    id: str
    profession: str
    name: str
    product: int
    qty_min: float
    qty_max: float
    learn: int
    yellow: int
    green: int
    grey: int
    colors_estimated: bool
    source: str
    reagents: tuple[tuple[int, int], ...]

    @property
    def avg_qty(self) -> float:
        return (float(self.qty_min) + float(self.qty_max)) / 2

    def color(self, skill: int) -> str:
        if skill < self.yellow:
            return "orange"
        if skill < self.green:
            return "yellow"
        if skill < self.grey:
            return "green"
        return "grey"


@dataclass
class Catalog:
    professions: dict[str, dict]
    items: dict[int, dict]
    recipes: dict[str, Recipe]
    by_product: dict[int, list[Recipe]] = field(default_factory=dict)
    by_reagent: dict[int, list[Recipe]] = field(default_factory=dict)
    nodes: dict[int, list[tuple[str, int]]] = field(default_factory=dict)
    vendors: dict[int, list[dict]] = field(default_factory=dict)   # item -> NPCs that sell it

    @classmethod
    def from_rows(cls, rows: dict[str, list[dict]]) -> "Catalog":
        reagents: dict[str, list[tuple[int, int]]] = {}
        for r in rows["reagents"]:
            reagents.setdefault(r["recipe_id"], []).append((r["item_id"], r["qty"]))
        recipes = {
            r["id"]: Recipe(
                id=r["id"], profession=r["profession_id"], name=r["name"], product=r["product_item_id"],
                qty_min=float(r["product_qty_min"]), qty_max=float(r["product_qty_max"]),
                learn=r["learn_skill"], yellow=r["yellow_at"], green=r["green_at"], grey=r["grey_at"],
                colors_estimated=r["colors_estimated"], source=r["source"],
                reagents=tuple(sorted(reagents.get(r["id"], []))))
            for r in rows["recipes"]
        }
        cat = cls(professions={p["id"]: p for p in rows["professions"]},
                  items={i["id"]: i for i in rows["items"]}, recipes=recipes)
        for rec in recipes.values():
            cat.by_product.setdefault(rec.product, []).append(rec)
            for item_id, _ in rec.reagents:
                cat.by_reagent.setdefault(item_id, []).append(rec)
        for n in rows["nodes"]:
            cat.nodes.setdefault(n["item_id"], []).append((n["profession_id"], n["skill_required"]))
        return cat

    def sellers(self, item_id: int, faction: str | None) -> list[dict]:
        """NPCs selling the item that this faction can buy from (all of them for a neutral house)."""
        rows = self.vendors.get(item_id) or []
        if faction == "alliance":
            return [v for v in rows if v.get("a", True)]
        if faction == "horde":
            return [v for v in rows if v.get("h", True)]
        return list(rows)

    def item_name(self, item_id: int, lang: str = "en") -> str:
        item = self.items.get(item_id) or {}
        if lang == "ru" and item.get("name_ru"):
            return item["name_ru"]
        return item.get("name", f"item {item_id}")

    def recipe_name(self, rec: Recipe, lang: str = "en") -> str:
        if lang == "ru" and (self.items.get(rec.product) or {}).get("name_ru"):
            return self.items[rec.product]["name_ru"]
        return rec.name


@dataclass(frozen=True)
class MarketView:
    prices: dict[int, int]                 # copper per unit
    popularity: dict[int, float]           # 0..1
    ah_cut: float = 0.05
    deposit: int = 0
    seen_at: datetime | None = None
    usual: dict[int, int] = field(default_factory=dict)   # 7-day usual AH price per unit
    faction: str | None = None                             # alliance | horde | neutral


@dataclass(frozen=True)
class Profile:
    skills: dict[str, int]
    gathered_free: bool = True


@dataclass(frozen=True)
class Cost:
    unit: int | None
    method: str            # ah | vendor | craft | gather | none
    recipe_id: str | None = None
    note: str = ""          # gather: "free:<profession>" or "valued"


@dataclass
class ReagentLine:
    item_id: int
    qty: int
    cost: Cost

    @property
    def total(self) -> int | None:
        return None if self.cost.unit is None else self.cost.unit * self.qty


@dataclass
class Deal:
    recipe: Recipe
    reagents: list[ReagentLine]
    cost: int
    sale_unit: int
    sold_on: str           # ah | vendor
    qty: float
    gross: int
    cut: int
    profit: int
    margin: float
    color: str
    popularity: float

    @property
    def slow(self) -> bool:
        return self.sold_on == "ah" and self.popularity < SLOW_SELLER

    @property
    def skillup(self) -> bool:
        return self.color in ("orange", "yellow")


@dataclass
class GatherDeal:
    item_id: int
    profession: str
    ah_net: int                 # per unit after the AH cut
    craft_value: int | None     # best per-unit value when crafted instead
    craft_recipe: Recipe | None
    popularity: float

    @property
    def profit(self) -> int:    # extra per unit from selling raw
        return self.ah_net - (self.craft_value or 0)


class Calculator:
    MAX_DEPTH = 3

    def __init__(self, catalog: Catalog, market: MarketView, profile: Profile) -> None:
        self.cat = catalog
        self.market = market
        self.profile = profile
        self._memo: dict[tuple[int, int], Cost] = {}

    # -- skills
    def skill(self, profession: str) -> int | None:
        return self.profile.skills.get(profession)

    def can_craft(self, rec: Recipe) -> bool:
        s = self.skill(rec.profession)
        return s is not None and s >= rec.learn

    def can_gather(self, item_id: int) -> str | None:
        for prof, need in self.cat.nodes.get(item_id, []):
            s = self.skill(prof)
            if s is not None and s >= need:
                return prof
        return None

    # -- costs
    def vendor_price(self, item_id: int) -> int | None:
        """Vendor price, if a vendor your faction can use sells it (when we know who sells it)."""
        price = (self.cat.items.get(item_id) or {}).get("vendor_buy_price")
        if not price:
            return None
        if self.cat.vendors.get(item_id) and not self.cat.sellers(item_id, self.market.faction):
            return None
        return price

    def unit_cost(self, item_id: int, depth: int = 0, stack: frozenset[int] = frozenset()) -> Cost:
        key = (item_id, depth)
        if key in self._memo:
            return self._memo[key]
        options: list[Cost] = []
        ah = self.market.prices.get(item_id)
        gather_prof = self.can_gather(item_id)
        if gather_prof:
            if self.profile.gathered_free:
                options.append(Cost(0, "gather", note=f"free:{gather_prof}"))
            else:
                value = ah if ah is not None else (self.cat.items.get(item_id) or {}).get("vendor_sell_price", 0)
                options.append(Cost(value, "gather", note="valued"))
        vendor = self.vendor_price(item_id)
        if vendor:
            options.append(Cost(vendor, "vendor"))
        if ah is not None:
            options.append(Cost(ah, "ah"))
        if depth < self.MAX_DEPTH and item_id not in stack:
            for rec in self.cat.by_product.get(item_id, []):
                if not self.can_craft(rec):
                    continue
                total = 0
                for rid, qty in rec.reagents:
                    c = self.unit_cost(rid, depth + 1, stack | {item_id})
                    if c.unit is None:
                        break
                    total += c.unit * qty
                else:
                    options.append(Cost(round(total / rec.avg_qty), "craft", recipe_id=rec.id))
        order = {"gather": 0, "vendor": 1, "ah": 2, "craft": 3}
        best = min(options, key=lambda c: (c.unit, order[c.method]), default=Cost(None, "none"))
        self._memo[key] = best
        return best

    def evaluate(self, rec: Recipe) -> Deal | None:
        lines = [ReagentLine(i, q, self.unit_cost(i, 1, frozenset({rec.product}))) for i, q in rec.reagents]
        if any(line.total is None for line in lines):
            return None
        cost = sum(line.total for line in lines)
        ah = self.market.prices.get(rec.product)
        qty = rec.avg_qty
        if ah is not None:
            sale_unit, sold_on = ah, "ah"
            gross = round(ah * qty)
            cut = round(gross * self.market.ah_cut) + self.market.deposit
        else:
            sale_unit = (self.cat.items.get(rec.product) or {}).get("vendor_sell_price", 0)
            sold_on = "vendor"
            gross = round(sale_unit * qty)
            cut = 0
        profit = gross - cut - cost
        margin = profit / cost if cost > 0 else float("inf") if profit > 0 else 0.0
        return Deal(recipe=rec, reagents=lines, cost=cost, sale_unit=sale_unit, sold_on=sold_on, qty=qty,
                    gross=gross, cut=cut, profit=profit, margin=margin,
                    color=rec.color(self.skill(rec.profession) or 0),
                    popularity=self.market.popularity.get(rec.product, 0.0))

    def deals(self) -> list[Deal]:
        out = []
        for rec in self.cat.recipes.values():
            if self.can_craft(rec):
                d = self.evaluate(rec)
                if d is not None:
                    out.append(d)
        return out

    def gather_deals(self, deals: list[Deal] | None = None) -> list[GatherDeal]:
        deals = deals if deals is not None else self.deals()
        by_recipe = {d.recipe.id: d for d in deals}
        out = []
        for item_id in self.cat.nodes:
            prof = self.can_gather(item_id)
            ah = self.market.prices.get(item_id)
            if not prof or ah is None:
                continue
            ah_net = round(ah * (1 - self.market.ah_cut))
            best_value, best_rec = None, None
            for rec in self.cat.by_reagent.get(item_id, []):
                d = by_recipe.get(rec.id)
                if not d:
                    continue
                qty = dict(rec.reagents)[item_id]
                # what one unit is worth inside this craft: net sale minus the other reagents
                own = next(line for line in d.reagents if line.item_id == item_id)
                others = d.cost - (own.total or 0)
                value = round((d.gross - d.cut - others) / qty)
                if best_value is None or value > best_value:
                    best_value, best_rec = value, rec
            if best_value is None or ah_net > best_value:
                out.append(GatherDeal(item_id, prof, ah_net, best_value, best_rec,
                                      self.market.popularity.get(item_id, 0.0)))
        return out


def sort_key(sort: str):
    if sort == "f":
        return lambda d: (-d.profit,)
    if sort == "m":
        return lambda d: (-getattr(d, "margin", 0.0), -d.profit)
    return lambda d: (-round(d.popularity, 3), -d.profit)


def select(calc: Calculator, filt: str, sort: str) -> list:
    """Deals for one filter (a, c, s, g) and sort (p, f, m)."""
    deals = calc.deals()
    if filt == "g":
        rows = calc.gather_deals(deals)
        if sort == "m":
            sort = "f"
    elif filt == "s":
        rows = [d for d in deals if d.skillup]
    elif filt == "c":
        rows = [d for d in deals if d.profit > 0 and d.sold_on == "ah"]
    else:
        rows = [d for d in deals if d.profit > 0]
    return sorted(rows, key=sort_key(sort))
