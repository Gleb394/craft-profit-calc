"""Text for bot messages (Telegram HTML), in the user's language."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from app.bot.i18n import TEXT, prof_name, t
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
    if s or (g and cc):
        parts.append(f"{s}{ss}")
    if cc and not g:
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


def _where(c, calc: Calculator, lang: str) -> str:
    cat = calc.cat
    if c.method == "craft" and c.recipe_id in cat.recipes:
        return f"{t(lang, 'method.craft')} ({escape(cat.recipe_name(cat.recipes[c.recipe_id], lang))})"
    if c.method == "gather" and c.note.startswith("free:"):
        return t(lang, "method.gather_free", prof=escape(_prof(cat, c.note[5:], lang)))
    if c.method == "gather":
        return t(lang, "method.gather_ah")
    return t(lang, f"method.{c.method}")


def recipe_card(d: Deal, calc: Calculator, seen_at: datetime | None, market_name: str, lang: str = "en") -> str:
    cat = calc.cat
    r = d.recipe
    made = f"{r.qty_min:g}" if r.qty_min == r.qty_max else f"{r.qty_min:g}–{r.qty_max:g}"
    source = t(lang, f"source.{r.source}") if f"source.{r.source}" in TEXT else r.source
    lines = [
        f"<b>{escape(cat.recipe_name(r, lang))}</b>",
        t(lang, "card.learn", prof=escape(_prof(cat, r.profession, lang)), learn=r.learn, source=source, made=made),
        t(lang, "card.color", icon=COLOR_ICON[d.color], color=t(lang, f"color.{d.color}"))
        + (t(lang, "card.estimated") if r.colors_estimated else ""),
        "",
        t(lang, "card.reagents"),
    ]
    for line in d.reagents:
        c = line.cost
        ah = calc.market.prices.get(line.item_id)
        alt = t(lang, "card.ah_alt", price=money(ah, lang=lang)) if ah is not None and c.method != "ah" else ""
        each = t(lang, "card.each", unit=money(c.unit, lang=lang), where=_where(c, calc, lang), alt=alt)
        lines.append(f"• {line.qty} × {escape(cat.item_name(line.item_id, lang))}: "
                     f"{money(line.total, lang=lang)} ({each})")
    lines += [
        "",
        t(lang, "card.cost", cost=money(d.cost, lang=lang)),
        t(lang, "card.sale", unit=money(d.sale_unit, lang=lang), qty=f"{d.qty:g}", gross=money(d.gross, lang=lang))
        + (t(lang, "card.vendor_only") if d.sold_on == "vendor" else ""),
    ]
    if d.sold_on == "ah":
        lines.append(t(lang, "card.cut", pct=f"{calc.market.ah_cut:.0%}", cut=money(d.cut, lang=lang)))
    lines.append(t(lang, "card.profit", profit=money(d.profit, signed=True, lang=lang), margin=pct(d.margin)))
    if d.sold_on == "ah":
        lines.append(t(lang, "card.demand", label=popularity_label(d.popularity, lang), score=f"{d.popularity:.2f}"))
    lines += ["", t(lang, "card.footer", market=escape(market_name), age=age(seen_at, lang))]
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
