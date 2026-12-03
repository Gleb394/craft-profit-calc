"""Inline keyboards. Callback data stays short (Telegram allows 64 bytes).

m                    main menu
pl                   profession list
p:<prof>             open the skill keypad
lv:<prof>:<n>        keypad showing n (not saved yet)
ls:<prof>:<n>        save skill n      lr:<prof>  remove      lt:<prof>  type a number
d:<f>:<s>:<page>     deals (filter a|c|s|g, sort p|f|m)
r:<recipe>:<f>:<s>:<page>   recipe card     g:<item>:<f>:<s>:<page>   gather card
al, al:t, al:p:<gold>, al:m:<pct>          alerts
st, st:g, st:mk, st:mk:<market>            settings
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton as B
from aiogram.types import InlineKeyboardMarkup

from app.calc.profit import FILTERS, PRIMARY_KINDS, SORTS, Deal, GatherDeal
from app.bot.format import money

PAGE_SIZE = 10
PROFIT_STEPS = [0, 1, 5, 10, 25, 50, 100]      # gold
MARGIN_STEPS = [0, 10, 20, 35, 50, 100]          # percent


def kb(rows: list[list[B]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu() -> InlineKeyboardMarkup:
    return kb([
        [B(text="🧪 My professions", callback_data="pl")],
        [B(text="💰 Find deals", callback_data="d:a:p:0")],
        [B(text="🔔 Alerts", callback_data="al"), B(text="⚙️ Settings", callback_data="st")],
    ])


def professions(profs: list[dict], skills: dict[str, int]) -> InlineKeyboardMarkup:
    rows, row = [], []
    for p in profs:
        mark = f"✅ {skills[p['id']]}" if p["id"] in skills else ""
        row.append(B(text=f"{p['name']} {mark}".strip(), callback_data=f"p:{p['id']}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([B(text="⬅️ Back", callback_data="m")])
    return kb(rows)


def keypad(prof: str, value: int, saved: bool) -> InlineKeyboardMarkup:
    def step(d: int) -> B:
        n = min(300, max(0, value + d))
        return B(text=f"{d:+d}", callback_data=f"lv:{prof}:{n}")

    bottom = [B(text="💾 Save", callback_data=f"ls:{prof}:{value}")]
    if saved:
        bottom.append(B(text="🗑 Remove", callback_data=f"lr:{prof}"))
    bottom.append(B(text="⬅️ Back", callback_data="pl"))
    return kb([
        [step(-25), step(-5), B(text=str(value), callback_data="noop"), step(5), step(25)],
        [step(-1), B(text="⌨️ Type a number", callback_data=f"lt:{prof}"), step(1)],
        bottom,
    ])


def deals(rows: list[Deal | GatherDeal], filt: str, sort: str, page: int) -> InlineKeyboardMarkup:
    pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages - 1)
    out = [
        [B(text=("✅ " if k == filt else "") + v, callback_data=f"d:{k}:{sort}:0") for k, v in FILTERS.items()][:2],
        [B(text=("✅ " if k == filt else "") + v, callback_data=f"d:{k}:{sort}:0") for k, v in FILTERS.items()][2:],
        [B(text=("✅ " if k == sort else "") + v, callback_data=f"d:{filt}:{k}:0") for k, v in SORTS.items()],
    ]
    start = page * PAGE_SIZE
    for n, d in enumerate(rows[start:start + PAGE_SIZE], start=start + 1):
        if isinstance(d, GatherDeal):
            out.append([B(text=f"{n}. 🌿 {money(d.ah_net)}", callback_data=f"g:{d.item_id}:{filt}:{sort}:{page}")])
        else:
            out.append([B(text=f"{n}. {d.recipe.name[:30]} {money(d.profit, signed=True)}",
                          callback_data=f"r:{d.recipe.id}:{filt}:{sort}:{page}")])
    nav = []
    if page > 0:
        nav.append(B(text="◀", callback_data=f"d:{filt}:{sort}:{page - 1}"))
    nav.append(B(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        nav.append(B(text="▶", callback_data=f"d:{filt}:{sort}:{page + 1}"))
    out.append(nav)
    out.append([B(text="⬅️ Menu", callback_data="m")])
    return kb(out)


def back_to_deals(filt: str, sort: str, page: int) -> InlineKeyboardMarkup:
    return kb([[B(text="⬅️ Back to deals", callback_data=f"d:{filt}:{sort}:{page}")]])


def _next(steps: list[int], cur: float) -> int:
    for s in steps:
        if s > cur:
            return s
    return steps[0]


def alerts(profile: dict) -> InlineKeyboardMarkup:
    gold = profile["alert_min_profit"] / 10000
    margin = float(profile["alert_min_margin"]) * 100
    return kb([
        [B(text="🔔 On" if profile["alerts_on"] else "🔕 Off", callback_data="al:t")],
        [B(text=f"Min profit: {gold:g}g ➡ {_next(PROFIT_STEPS, gold)}g",
           callback_data=f"al:p:{_next(PROFIT_STEPS, gold)}")],
        [B(text=f"Min margin: {margin:.0f}% ➡ {_next(MARGIN_STEPS, margin)}%",
           callback_data=f"al:m:{_next(MARGIN_STEPS, margin)}")],
        [B(text="⬅️ Back", callback_data="m")],
    ])


def settings_menu(profile: dict, market_name: str) -> InlineKeyboardMarkup:
    return kb([
        [B(text=f"🏛 Auction house: {market_name}", callback_data="st:mk")],
        [B(text=("✅" if profile["gathered_free"] else "⬜") + " Count my gathered mats as free",
           callback_data="st:g")],
        [B(text="⬅️ Back", callback_data="m")],
    ])


def markets(items: list[dict], current: str | None) -> InlineKeyboardMarkup:
    rows = [[B(text=("✅ " if m["id"] == current else "") + m["name"], callback_data=f"st:mk:{m['id']}")]
            for m in items]
    rows.append([B(text="⬅️ Back", callback_data="st")])
    return kb(rows)


def is_primary(prof: dict) -> bool:
    return prof["kind"] in PRIMARY_KINDS
