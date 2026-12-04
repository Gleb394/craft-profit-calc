"""Text for bot messages (Telegram HTML), in the user's language."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from app.bot.i18n import TEXT, prof_name, t
from app.bot.zones import zone_name
from app.calc.profit import Calculator, Deal, GatherDeal

COLOR_ICON = {"orange": "🟧", "yellow": "🟨", "green": "🟩", "grey": "⬜"}
COIN = {"ru": ("з", "с", "м"), "en": ("g", "s", "c")}


def money(copper: float | int | None, signed: bool = False, lang: str = "en") -> str:
    if copper is None:
        return "?"
    gs, ss, cs = COIN.get(lang, COIN["en"])
    c = round(copper)
    sign = "-" if c < 0 else ("+" if signed and c > 0 else "")
    c = abs(c)
    g, rest = divmod(c, 10000)
    s, cc = divmod(rest, 100)
    parts = []
    if g:
        parts.append(f"{g:,}{gs}".replace(",", " "))
    if s:
        parts.append(f"{s}{ss}")
    if cc and not (g and s):
        parts.append(f"{cc}{cs}")
    return sign + (" ".join(parts) or f"0{cs}")


def pct(x: float) -> str:
    if x == float("inf") or x > 10:
        return ">1000%"
    return f"{x * 100:.0f}%"


def age(ts: datetime | None, lang: str = "en") -> str:
    if not ts:
        return t(lang, "age.never")
    mins = int((datetime.now(timezone.utc) - ts).total_seconds() // 60)
    if mins < 60:
        return t(lang, "age.min", n=mins)
    if mins < 48 * 60:
        return t(lang, "age.h", n=mins // 60)
    return t(lang, "age.d", n=mins // 1440)


def popularity_label(score: float, lang: str = "en") -> str:
    if score >= 0.6:
        return t(lang, "pop.fast")
    if score >= 0.3:
        return t(lang, "pop.steady")
    if score >= 0.15:
        return t(lang, "pop.slow")
    return t(lang, "pop.rare")


def deal_line(n: int, d: Deal | GatherDeal, calc: Calculator, lang: str = "en") -> str:
    if isinstance(d, GatherDeal):
        name = escape(calc.cat.item_name(d.item_id, lang))
        vs = (t(lang, "line.vs", value=money(d.craft_value, lang=lang)) if d.craft_value is not None
              else t(lang, "line.no_better"))
        return t(lang, "line.raw", n=n, name=name, net=money(d.ah_net, lang=lang), vs=vs)
    tags = []
    if d.skillup:
        tags.append(COLOR_ICON[d.color])
    if d.slow:
        tags.append("⚠️")
    if d.sold_on == "vendor":
        tags.append("🏪")
    name = escape(calc.cat.recipe_name(d.recipe, lang))
    return (f"{n}. <b>{name}</b> {money(d.profit, signed=True, lang=lang)}"
            f" ({pct(d.margin)}) {' '.join(tags)}").rstrip()


def _prof(cat, prof_id: str, lang: str) -> str:
    return prof_name(cat.professions.get(prof_id, {"id": prof_id, "name": prof_id}), lang)


PROF_EMOJI = {"alchemy": "⚗️", "blacksmithing": "⚒️", "enchanting": "✨", "engineering": "⚙️",
              "leatherworking": "🧤", "tailoring": "🧵", "mining": "⛏️", "herbalism": "🌿",
              "skinning": "🔪", "cooking": "🍳", "first_aid": "🩹", "fishing": "🎣"}
PRICEY = 1.5          # AH price this many times the vendor's or the usual price gets a warning
MAX_SELLERS = 2


def _options(line, calc: Calculator, lang: str) -> list[str]:
    """Every way to get one reagent, cheapest (the one we used) first, the chosen one in bold."""
    cat, c, item = calc.cat, line.cost, line.item_id
    ah = calc.market.prices.get(item)
    vendor = calc.vendor_price(item)
    opts: list[tuple[int, str, str]] = []           # (price, method, text)
    if c.method == "gather":
        text = (t(lang, "card.opt_gather", prof=escape(_prof(cat, c.note[5:], lang)))
                if c.note.startswith("free:") else t(lang, "card.opt_gather_ah"))
        opts.append((c.unit or 0, "gather", text))
    if c.method == "craft" and c.recipe_id in cat.recipes:
        opts.append((c.unit, "craft", t(lang, "card.opt_craft", price=money(c.unit, lang=lang))))
    if vendor:
        opts.append((vendor, "vendor", t(lang, "card.opt_vendor", price=money(vendor, lang=lang))))
    if ah is not None:
        text = t(lang, "card.opt_ah", price=money(ah, lang=lang))
        usual = calc.market.usual.get(item)
        if vendor and ah > vendor * PRICEY:
            text += " " + t(lang, "card.pricey")
        elif usual and ah > usual * PRICEY:
            text += " " + t(lang, "card.pricey_usual", usual=money(usual, lang=lang))
        opts.append((ah, "ah", text))
    elif vendor or c.method in ("craft", "gather"):
        opts.append((10 ** 12, "none", t(lang, "card.no_ah")))
    opts.sort(key=lambda o: (o[1] != c.method, o[0]))
    return [f"<b>{o[2]}</b>" if o[1] == c.method else o[2] for o in opts]


def _sellers(item_id: int, calc: Calculator, lang: str) -> str | None:
    known = calc.cat.vendors.get(item_id)
    if not known:
        return None
    rows = calc.cat.sellers(item_id, calc.market.faction)
    if not rows:
        return None
    rows = sorted(rows, key=lambda v: (zone_name(v.get("zone"), lang) is None, -(v.get("popularity") or 0)))
    parts = []
    for v in rows[:MAX_SELLERS]:
        zone = zone_name(v.get("zone"), lang)
        parts.append(escape(v["npc"]) + (f" ({escape(zone)})" if zone else ""))
    text = t(lang, "card.sellers", list=", ".join(parts))
    if len(rows) > MAX_SELLERS:
        text += t(lang, "card.more_sellers", n=len(rows) - MAX_SELLERS)
    return text


def recipe_card(d: Deal, calc: Calculator, seen_at: datetime | None, market_name: str, lang: str = "en") -> str:
    cat = calc.cat
    r = d.recipe
    made = f"{r.qty_min:g}" if r.qty_min == r.qty_max else f"{r.qty_min:g}–{r.qty_max:g}"
    learn = t(lang, f"learn.{r.source}") if f"learn.{r.source}" in TEXT else escape(str(r.source))
    lines = [
        f"<b>{escape(cat.recipe_name(r, lang))}</b>",
        t(lang, "card.head", emoji=PROF_EMOJI.get(r.profession, "🛠"), prof=escape(_prof(cat, r.profession, lang)),
          learn=r.learn, icon=COLOR_ICON[d.color], skill=t(lang, f"skill.{d.color}"))
        + (t(lang, "card.estimated") if r.colors_estimated else ""),
        t(lang, "card.learn_where", source=learn) + (t(lang, "card.makes", made=made) if made != "1" else ""),
        "",
        t(lang, "card.reagents"),
    ]
    for line in d.reagents:
        c = line.cost
        name = escape(cat.item_name(line.item_id, lang))
        head = f"• {line.qty} × {name} — <b>{money(line.total, lang=lang)}</b>"
        if line.qty > 1:
            head += f" ({t(lang, 'card.per_unit', unit=money(c.unit, lang=lang))})"
        lines.append(head)
        lines.append("   " + " · ".join(_options(line, calc, lang)))
        if c.method == "vendor" or calc.vendor_price(line.item_id):
            sellers = _sellers(line.item_id, calc, lang)
            if sellers:
                lines.append("   " + sellers)
    if d.sold_on == "ah":
        sale = (t(lang, "card.sale", gross=money(d.gross, lang=lang)) if d.qty == 1 else
                t(lang, "card.sale_qty", unit=money(d.sale_unit, lang=lang), qty=f"{d.qty:g}",
                  gross=money(d.gross, lang=lang)))
        sale += t(lang, "card.cut", pct=f"{calc.market.ah_cut:.0%}", cut=money(d.cut, lang=lang))
    else:
        sale = (t(lang, "card.sale_qty", unit=money(d.sale_unit, lang=lang), qty=f"{d.qty:g}",
                  gross=money(d.gross, lang=lang)) + t(lang, "card.vendor_only"))
    profit = t(lang, "card.profit", profit=money(d.profit, signed=True, lang=lang), margin=pct(d.margin))
    if d.sold_on == "ah":
        profit += t(lang, "card.demand", label=popularity_label(d.popularity, lang))
    lines += ["", t(lang, "card.cost", cost=money(d.cost, lang=lang)), sale, profit,
              "", t(lang, "card.footer", market=escape(market_name), age=age(seen_at, lang))]
    return "\n".join(lines)


def gather_card(g: GatherDeal, calc: Calculator, seen_at: datetime | None, market_name: str,
                lang: str = "en") -> str:
    cat = calc.cat
    name = escape(cat.item_name(g.item_id, lang))
    lines = [
        t(lang, "gather.title", name=name, prof=escape(_prof(cat, g.profession, lang))),
        t(lang, "gather.ah", price=money(calc.market.prices.get(g.item_id), lang=lang),
          net=money(g.ah_net, lang=lang)),
    ]
    if g.craft_recipe:
        lines.append(t(lang, "gather.best", recipe=escape(cat.recipe_name(g.craft_recipe, lang)),
                       value=money(g.craft_value, lang=lang), name=name))
        lines.append(t(lang, "gather.more", diff=money(g.profit, signed=True, lang=lang)))
    else:
        lines.append(t(lang, "gather.none"))
    lines += [t(lang, "gather.demand", label=popularity_label(g.popularity, lang)), "",
              t(lang, "card.footer", market=escape(market_name), age=age(seen_at, lang))]
    return "\n".join(lines)
