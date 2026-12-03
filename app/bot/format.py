"""Text for bot messages (Telegram HTML)."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from app.calc.profit import Calculator, Deal, GatherDeal

COLOR_ICON = {"orange": "🟧", "yellow": "🟨", "green": "🟩", "grey": "⬜"}
METHOD_LABEL = {"ah": "AH", "vendor": "vendor", "craft": "craft it", "gather": "gather", "none": "no price"}


def money(copper: float | int | None, signed: bool = False) -> str:
    if copper is None:
        return "?"
    c = round(copper)
    sign = "-" if c < 0 else ("+" if signed and c > 0 else "")
    c = abs(c)
    g, rest = divmod(c, 10000)
    s, cc = divmod(rest, 100)
    parts = []
    if g:
        parts.append(f"{g:,}g".replace(",", " "))
    if s or (g and cc):
        parts.append(f"{s}s")
    if cc and not g:
        parts.append(f"{cc}c")
    return sign + (" ".join(parts) or "0c")


def pct(x: float) -> str:
    if x == float("inf") or x > 10:
        return ">1000%"
    return f"{x * 100:.0f}%"


def age(ts: datetime | None) -> str:
    if not ts:
        return "never"
    mins = int((datetime.now(timezone.utc) - ts).total_seconds() // 60)
    if mins < 60:
        return f"{mins} min ago"
    if mins < 48 * 60:
        return f"{mins // 60} h ago"
    return f"{mins // 1440} days ago"


def popularity_label(score: float) -> str:
    if score >= 0.6:
        return "🔥 sells fast"
    if score >= 0.3:
        return "👍 sells steadily"
    if score >= 0.15:
        return "🐢 sells slowly"
    return "⚠️ rarely sells"


def deal_line(n: int, d: Deal | GatherDeal, calc: Calculator) -> str:
    if isinstance(d, GatherDeal):
        name = escape(calc.cat.item_name(d.item_id))
        vs = f"vs {money(d.craft_value)} crafted" if d.craft_value is not None else "no better craft"
        return f"{n}. <b>{name}</b>: sell raw {money(d.ah_net)} each ({vs})"
    tags = []
    if d.skillup:
        tags.append(COLOR_ICON[d.color])
    if d.slow:
        tags.append("⚠️")
    if d.sold_on == "vendor":
        tags.append("🏪")
    return (f"{n}. <b>{escape(d.recipe.name)}</b> {money(d.profit, signed=True)}"
            f" ({pct(d.margin)}) {' '.join(tags)}").rstrip()


def recipe_card(d: Deal, calc: Calculator, seen_at: datetime | None, market_name: str) -> str:
    cat = calc.cat
    r = d.recipe
    prof = cat.professions.get(r.profession, {}).get("name", r.profession)
    made = f"{r.qty_min:g}" if r.qty_min == r.qty_max else f"{r.qty_min:g}–{r.qty_max:g}"
    lines = [
        f"<b>{escape(r.name)}</b>",
        f"{escape(prof)} {r.learn} · learned from {r.source} · makes {made}",
        f"Skill colour for you: {COLOR_ICON[d.color]} {d.color}"
        + (" (estimated)" if r.colors_estimated else ""),
        "",
        "<b>Reagents</b>",
    ]
    for line in d.reagents:
        c = line.cost
        where = METHOD_LABEL[c.method]
        if c.method == "craft" and c.recipe_id in cat.recipes:
            where = f"craft ({escape(cat.recipes[c.recipe_id].name)})"
        elif c.note:
            where = escape(c.note)
        ah = calc.market.prices.get(line.item_id)
        alt = f", AH {money(ah)}" if ah is not None and c.method != "ah" else ""
        lines.append(f"• {line.qty} × {escape(cat.item_name(line.item_id))}: "
                     f"{money(line.total)} ({money(c.unit)} each, {where}{alt})")
    lines += [
        "",
        f"Reagent cost: <b>{money(d.cost)}</b>",
        f"Sale: {money(d.sale_unit)} × {d.qty:g} = {money(d.gross)}"
        + (" (vendor, not on AH)" if d.sold_on == "vendor" else ""),
    ]
    if d.sold_on == "ah":
        lines.append(f"AH cut ({calc.market.ah_cut:.0%}): -{money(d.cut)}")
    lines += [
        f"Profit: <b>{money(d.profit, signed=True)}</b> ({pct(d.margin)})",
        f"Demand: {popularity_label(d.popularity)} (score {d.popularity:.2f})" if d.sold_on == "ah" else "",
        "",
        f"<i>{escape(market_name)}, prices from {age(seen_at)}</i>",
    ]
    return "\n".join(x for x in lines if x is not None)


def gather_card(g: GatherDeal, calc: Calculator, seen_at: datetime | None, market_name: str) -> str:
    cat = calc.cat
    name = escape(cat.item_name(g.item_id))
    lines = [
        f"<b>{name}</b> (gathered with {escape(cat.professions.get(g.profession, {}).get('name', g.profession))})",
        f"AH price: {money(calc.market.prices.get(g.item_id))}, after cut {money(g.ah_net)} each",
    ]
    if g.craft_recipe:
        lines.append(f"Best use in your crafts: {escape(g.craft_recipe.name)}, worth {money(g.craft_value)} per {name}")
        lines.append(f"Selling raw earns {money(g.profit, signed=True)} more per unit.")
    else:
        lines.append("None of your recipes turn it into something worth more.")
    lines += [f"Demand: {popularity_label(g.popularity)}", "", f"<i>{escape(market_name)}, prices from {age(seen_at)}</i>"]
    return "\n".join(lines)
