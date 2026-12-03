"""Inline keyboards. Callback data stays short (Telegram allows 64 bytes).

m                    main menu
pl                   profession list
p:<prof>             open the skill keypad
lv:<prof>:<n>        keypad showing n (not saved yet)
ls:<prof>:<n>        save skill n      lr:<prof>  remove      lt:<prof>  type a number
d:<f>:<s>:<page>     deals (filter a|c|s|g, sort p|f|m)
r:<recipe>:<f>:<s>:<page>   recipe card     g:<item>:<f>:<s>:<page>   gather card
al, al:t, al:p:<gold>, al:m:<pct>          alerts
st, st:g, st:l, st:mk, st:mk:<market>      settings (st:l switches language)
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton as B
from aiogram.types import InlineKeyboardMarkup

from app.bot.format import money
from app.bot.i18n import FACTIONS, prof_name, t
from app.calc.profit import FILTERS, PRIMARY_KINDS, SORTS, Calculator, Deal, GatherDeal

PAGE_SIZE = 10
PROFIT_STEPS = [0, 1, 5, 10, 25, 50, 100]      # gold
MARGIN_STEPS = [0, 10, 20, 35, 50, 100]          # percent


def kb(rows: list[list[B]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def main_menu(lang: str) -> InlineKeyboardMarkup:
    return kb([
        [B(text=t(lang, "menu.profs"), callback_data="pl")],
        [B(text=t(lang, "menu.deals"), callback_data="d:a:p:0")],
        [B(text=t(lang, "menu.alerts"), callback_data="al"), B(text=t(lang, "menu.settings"), callback_data="st")],
    ])


def professions(profs: list[dict], skills: dict[str, int], lang: str) -> InlineKeyboardMarkup:
    rows, row = [], []
    for p in profs:
        mark = f"✅ {skills[p['id']]}" if p["id"] in skills else ""
        row.append(B(text=f"{prof_name(p, lang)} {mark}".strip(), callback_data=f"p:{p['id']}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([B(text=t(lang, "back"), callback_data="m")])
    return kb(rows)


def keypad(prof: str, value: int, saved: bool, lang: str) -> InlineKeyboardMarkup:
    def step(d: int) -> B:
        n = min(300, max(0, value + d))
        return B(text=f"{d:+d}", callback_data=f"lv:{prof}:{n}")

    bottom = [B(text=t(lang, "save"), callback_data=f"ls:{prof}:{value}")]
    if saved:
        bottom.append(B(text=t(lang, "remove"), callback_data=f"lr:{prof}"))
    bottom.append(B(text=t(lang, "back"), callback_data="pl"))
    return kb([
        [step(-25), step(-5), B(text=str(value), callback_data="noop"), step(5), step(25)],
        [step(-1), B(text=t(lang, "type_number"), callback_data=f"lt:{prof}"), step(1)],
        bottom,
    ])


def deals(rows: list[Deal | GatherDeal], filt: str, sort: str, page: int, calc: Calculator,
          lang: str, faction: str | None = None) -> InlineKeyboardMarkup:
    pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages - 1)
    fbtn = [B(text=("✅ " if k == filt else "") + t(lang, f"filter.{k}"), callback_data=f"d:{k}:{sort}:0")
            for k in FILTERS]
    out = [
        [B(text=("✅ " if f == faction else "") + t(lang, f"faction.short.{f}"),
           callback_data=f"df:{f}:{filt}:{sort}") for f in FACTIONS],
        fbtn[:2], fbtn[2:],
        [B(text=("✅ " if k == sort else "") + t(lang, f"sort.{k}"), callback_data=f"d:{filt}:{k}:0")
         for k in SORTS],
    ]
    start = page * PAGE_SIZE
    for n, d in enumerate(rows[start:start + PAGE_SIZE], start=start + 1):
        if isinstance(d, GatherDeal):
            name = calc.cat.item_name(d.item_id, lang)[:30]
            out.append([B(text=f"{n}. 🌿 {name} {money(d.ah_net, lang=lang)}",
                          callback_data=f"g:{d.item_id}:{filt}:{sort}:{page}")])
        else:
            name = calc.cat.recipe_name(d.recipe, lang)[:30]
            out.append([B(text=f"{n}. {name} {money(d.profit, signed=True, lang=lang)}",
                          callback_data=f"r:{d.recipe.id}:{filt}:{sort}:{page}")])
    nav = []
    if page > 0:
        nav.append(B(text="◀", callback_data=f"d:{filt}:{sort}:{page - 1}"))
    nav.append(B(text=f"{page + 1}/{pages}", callback_data="noop"))
    if page < pages - 1:
        nav.append(B(text="▶", callback_data=f"d:{filt}:{sort}:{page + 1}"))
    out.append(nav)
    out.append([B(text=t(lang, "back.menu"), callback_data="m")])
    return kb(out)


def back_to_deals(filt: str, sort: str, page: int, lang: str) -> InlineKeyboardMarkup:
    return kb([[B(text=t(lang, "back.deals"), callback_data=f"d:{filt}:{sort}:{page}")]])


def _next(steps: list[int], cur: float) -> int:
    for s in steps:
        if s > cur:
            return s
    return steps[0]


def alerts(profile: dict, lang: str) -> InlineKeyboardMarkup:
    gold = profile["alert_min_profit"] / 10000
    margin = float(profile["alert_min_margin"]) * 100
    return kb([
        [B(text=t(lang, "alerts_on") if profile["alerts_on"] else t(lang, "alerts_off"), callback_data="al:t")],
        [B(text=t(lang, "min_profit", cur=f"{gold:g}", nxt=_next(PROFIT_STEPS, gold)),
           callback_data=f"al:p:{_next(PROFIT_STEPS, gold)}")],
        [B(text=t(lang, "min_margin", cur=f"{margin:.0f}", nxt=_next(MARGIN_STEPS, margin)),
           callback_data=f"al:m:{_next(MARGIN_STEPS, margin)}")],
        [B(text=t(lang, "back"), callback_data="m")],
    ])


def settings_menu(profile: dict, market_name: str, lang: str, ruleset: str, faction: str) -> InlineKeyboardMarkup:
    return kb([
        [B(text=t(lang, "set_market", name=market_name), callback_data="noop")],
        [B(text=t(lang, "set_ruleset", name=t(lang, f"ruleset.{ruleset}")), callback_data="st:r")],
        [B(text=t(lang, "set_faction", name=t(lang, f"faction.{faction}")), callback_data="st:f")],
        [B(text=t(lang, "set_free", mark="✅" if profile["gathered_free"] else "⬜"), callback_data="st:g")],
        [B(text=t(lang, "set_lang"), callback_data="st:l")],
        [B(text=t(lang, "set_other_market"), callback_data="st:mk")],
        [B(text=t(lang, "back"), callback_data="m")],
    ])


def rulesets(current: str, lang: str) -> InlineKeyboardMarkup:
    from app.bot.i18n import RULESETS
    rows = [[B(text=("✅ " if r == current else "") + t(lang, f"ruleset.{r}"), callback_data=f"st:r:{r}")]
            for r in RULESETS]
    rows.append([B(text=t(lang, "back"), callback_data="st")])
    return kb(rows)


def markets(items: list[dict], current: str | None, lang: str) -> InlineKeyboardMarkup:
    from app.bot.i18n import market_label
    rows = [[B(text=("✅ " if m["id"] == current else "") + market_label(m, lang), callback_data=f"st:mk:{m['id']}")]
            for m in items]
    rows.append([B(text=t(lang, "back"), callback_data="st")])
    return kb(rows)


def is_primary(prof: dict) -> bool:
    return prof["kind"] in PRIMARY_KINDS
