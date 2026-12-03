"""Commands and button callbacks. Every menu edits the same message."""
from __future__ import annotations

import asyncio
import io
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from app import db, service
from app.bot import format as fmt
from app.bot import menus
from app.bot.i18n import FACTIONS, LANGS, PROFESSIONS_RU, RULESETS, market_label, norm, prof_name, t
from app.calc.profit import FILTERS, SORTS, Deal
from app.config import settings
from app.prices.csv_import import market_data_from_text, market_for_file

log = logging.getLogger(__name__)
router = Router()


class Typing(StatesGroup):
    skill = State()
    import_file = State()


def run(fn, *args, **kwargs):
    return asyncio.to_thread(fn, *args, **kwargs)


async def profile_lang(uid: int) -> tuple[dict, str]:
    profile = await run(db.get_profile, uid)
    return profile, norm(profile.get("lang"))


async def show(target: Message | CallbackQuery, text: str, markup=None) -> None:
    """Edit the menu message when coming from a button, otherwise send a new one."""
    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
        except TelegramBadRequest as e:
            if "message is not modified" not in str(e):
                raise
        await target.answer()
    else:
        await target.answer(text, reply_markup=markup, disable_web_page_preview=True)


def profession_list() -> list[dict]:
    return list(service.catalog().professions.values())


def match_profession(text: str) -> dict | None:
    q = text.strip().lower().replace(" ", "_")
    names = {}
    for p in profession_list():
        for n in (p["id"], p["name"], PROFESSIONS_RU.get(p["id"], "")):
            if n:
                names[n.lower().replace(" ", "_")] = p
    if q in names:
        return names[q]
    starts = {id(p): p for n, p in names.items() if n.startswith(q)}
    return next(iter(starts.values())) if len(starts) == 1 else None


def profile_summary(profile: dict, lang: str) -> str:
    cat = service.catalog()
    if not profile["skills"]:
        return t(lang, "no_profs")
    parts = [f"{escape(prof_name(cat.professions[p], lang))} {s}" for p, s in sorted(profile["skills"].items())
             if p in cat.professions]
    return t(lang, "your_profs", list=", ".join(parts))


async def check_slot(uid: int, prof_id: str, lang: str) -> str | None:
    """Max two primary professions (crafting + gathering)."""
    profile = await run(db.get_profile, uid)
    cat = service.catalog()
    prof = cat.professions[prof_id]
    if not menus.is_primary(prof) or prof_id in profile["skills"]:
        return None
    primaries = [p for p in profile["skills"] if menus.is_primary(cat.professions[p])]
    if len(primaries) >= 2:
        names = t(lang, "and").join(prof_name(cat.professions[p], lang) for p in primaries)
        return t(lang, "two_primaries", names=names)
    return None


# ---------------------------------------------------------------- main menu

@router.message(CommandStart())
@router.message(Command("menu"))
async def start(message: Message, state: FSMContext) -> None:
    await state.clear()
    profile, lang = await profile_lang(message.from_user.id)
    await message.answer(t(lang, "help") + "\n\n" + profile_summary(profile, lang), reply_markup=menus.main_menu(lang))


@router.message(Command("help"))
async def help_(message: Message) -> None:
    _, lang = await profile_lang(message.from_user.id)
    await message.answer(t(lang, "help"))


@router.callback_query(F.data == "m")
async def cb_main(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    profile, lang = await profile_lang(cq.from_user.id)
    await show(cq, profile_summary(profile, lang), menus.main_menu(lang))


@router.callback_query(F.data == "noop")
async def cb_noop(cq: CallbackQuery) -> None:
    await cq.answer()


# ---------------------------------------------------------------- professions

@router.callback_query(F.data == "pl")
async def cb_professions(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    profile, lang = await profile_lang(cq.from_user.id)
    await show(cq, t(lang, "pick_prof"), menus.professions(profession_list(), profile["skills"], lang))


async def show_keypad(target, uid: int, prof_id: str, value: int | None = None) -> None:
    profile, lang = await profile_lang(uid)
    saved = profile["skills"].get(prof_id)
    value = value if value is not None else (saved if saved is not None else 1)
    name = prof_name(service.catalog().professions[prof_id], lang)
    note = t(lang, "saved_note", value=saved) if saved is not None else t(lang, "not_saved")
    await show(target, t(lang, "skill_screen", name=escape(name), value=value, note=note),
               menus.keypad(prof_id, value, saved is not None, lang))


@router.callback_query(F.data.startswith("p:"))
async def cb_prof(cq: CallbackQuery) -> None:
    prof_id = cq.data[2:]
    if prof_id not in service.catalog().professions:
        _, lang = await profile_lang(cq.from_user.id)
        return await cq.answer(t(lang, "unknown_prof"))
    await show_keypad(cq, cq.from_user.id, prof_id)


@router.callback_query(F.data.startswith("lv:"))
async def cb_level(cq: CallbackQuery) -> None:
    _, prof_id, n = cq.data.split(":")
    await show_keypad(cq, cq.from_user.id, prof_id, max(0, min(300, int(n))))


@router.callback_query(F.data.startswith("ls:"))
async def cb_save(cq: CallbackQuery) -> None:
    _, prof_id, n = cq.data.split(":")
    _, lang = await profile_lang(cq.from_user.id)
    problem = await check_slot(cq.from_user.id, prof_id, lang)
    if problem:
        return await cq.answer(problem, show_alert=True)
    await run(db.set_skill, cq.from_user.id, prof_id, int(n))
    profile, lang = await profile_lang(cq.from_user.id)
    await show(cq, t(lang, "saved") + profile_summary(profile, lang),
               menus.professions(profession_list(), profile["skills"], lang))


@router.callback_query(F.data.startswith("lr:"))
async def cb_remove(cq: CallbackQuery) -> None:
    await run(db.remove_profession, cq.from_user.id, cq.data[3:])
    profile, lang = await profile_lang(cq.from_user.id)
    await show(cq, t(lang, "removed") + profile_summary(profile, lang),
               menus.professions(profession_list(), profile["skills"], lang))


@router.callback_query(F.data.startswith("lt:"))
async def cb_type(cq: CallbackQuery, state: FSMContext) -> None:
    prof_id = cq.data[3:]
    _, lang = await profile_lang(cq.from_user.id)
    await state.set_state(Typing.skill)
    await state.update_data(prof=prof_id)
    name = prof_name(service.catalog().professions[prof_id], lang)
    await show(cq, t(lang, "send_skill", name=escape(name)),
               menus.kb([[menus.B(text=t(lang, "cancel"), callback_data=f"p:{prof_id}")]]))


@router.message(Typing.skill)
async def typed_skill(message: Message, state: FSMContext) -> None:
    _, lang = await profile_lang(message.from_user.id)
    text = (message.text or "").strip()
    if not text.isdigit() or not 0 <= int(text) <= 300:
        return await message.answer(t(lang, "bad_number"))
    prof_id = (await state.get_data())["prof"]
    problem = await check_slot(message.from_user.id, prof_id, lang)
    await state.clear()
    if problem:
        return await message.answer(problem, reply_markup=menus.main_menu(lang))
    await run(db.set_skill, message.from_user.id, prof_id, int(text))
    profile, lang = await profile_lang(message.from_user.id)
    await message.answer(t(lang, "saved") + profile_summary(profile, lang),
                         reply_markup=menus.professions(profession_list(), profile["skills"], lang))


@router.message(Command("setprof"))
async def cmd_setprof(message: Message, command: CommandObject) -> None:
    _, lang = await profile_lang(message.from_user.id)
    args = (command.args or "").rsplit(maxsplit=1)
    if len(args) != 2 or not args[1].isdigit():
        return await message.answer(t(lang, "setprof_usage"))
    prof = match_profession(args[0])
    skill = int(args[1])
    if not prof:
        names = ", ".join(prof_name(p, lang).lower() for p in profession_list())
        return await message.answer(t(lang, "setprof_unknown", names=names))
    if not 0 <= skill <= 300:
        return await message.answer(t(lang, "skill_range"))
    problem = await check_slot(message.from_user.id, prof["id"], lang)
    if problem:
        return await message.answer(problem)
    await run(db.set_skill, message.from_user.id, prof["id"], skill)
    profile, lang = await profile_lang(message.from_user.id)
    await message.answer(t(lang, "saved") + profile_summary(profile, lang), reply_markup=menus.main_menu(lang))


# ---------------------------------------------------------------- deals

def market_name(market_id: str | None, lang: str = "ru") -> str:
    return market_label(db.market(market_id) if market_id else None, lang)


async def render_deals(target, uid: int, filt: str, sort: str, page: int) -> None:
    profile, lang = await profile_lang(uid)
    if not profile["skills"]:
        return await show(target, profile_summary(profile, lang), menus.main_menu(lang))
    res = await run(service.results, profile, filt, sort)
    if res is None:
        return await show(target, t(lang, "no_prices"), menus.main_menu(lang))
    rows, meta = res
    calc, _ = await run(service.calculator, profile)
    name = await run(market_name, meta["market_id"], lang)
    pages = max(1, (len(rows) + menus.PAGE_SIZE - 1) // menus.PAGE_SIZE)
    page = min(page, pages - 1)
    market = await run(db.market, meta["market_id"])
    wanted = (service.ruleset_of(profile), service.faction_of(profile))
    note = ""
    if market and market.get("ruleset") and (market["ruleset"], market["faction"]) != wanted \
            and not profile.get("market_id"):
        note = t(lang, "no_house", ruleset=t(lang, f"ruleset.{wanted[0]}"),
                 faction=t(lang, f"faction.{wanted[1]}"), market=escape(name)) + "\n"
    head = note + t(lang, "deals_head", filter=t(lang, f"filter.{filt}"), sort=t(lang, f"sort.{sort}").lower(),
             n=len(rows), market=escape(name), age=fmt.age(meta["seen_at"], lang))
    start = page * menus.PAGE_SIZE
    body = [fmt.deal_line(n, d, calc, lang) for n, d in
            enumerate(rows[start:start + menus.PAGE_SIZE], start=start + 1)] or [t(lang, "deals_empty")]
    await show(target, head + "\n" + "\n".join(body) + "\n" + t(lang, "legend"),
               menus.deals(rows, filt, sort, page, calc, lang,
                           None if profile.get("market_id") else service.faction_of(profile)))


@router.callback_query(F.data.startswith("d:"))
async def cb_deals(cq: CallbackQuery) -> None:
    _, filt, sort, page = cq.data.split(":")
    if filt not in FILTERS or sort not in SORTS:
        return await cq.answer()
    await render_deals(cq, cq.from_user.id, filt, sort, int(page))


@router.callback_query(F.data.startswith("df:"))
async def cb_deals_faction(cq: CallbackQuery) -> None:
    _, faction, filt, sort = cq.data.split(":")
    if faction not in FACTIONS or filt not in FILTERS or sort not in SORTS:
        return await cq.answer()
    await run(db.update_profile, cq.from_user.id, faction=faction, market_id=None)
    await render_deals(cq, cq.from_user.id, filt, sort, 0)


@router.message(Command("deals"))
async def cmd_deals(message: Message) -> None:
    await render_deals(message, message.from_user.id, "a", "p", 0)


@router.callback_query(F.data.startswith("r:"))
async def cb_recipe(cq: CallbackQuery) -> None:
    _, rid, filt, sort, page = cq.data.split(":")
    profile, lang = await profile_lang(cq.from_user.id)
    built = await run(service.calculator, profile)
    rec = service.catalog().recipes.get(rid)
    if not built or not rec:
        return await cq.answer(t(lang, "gone"))
    calc, meta = built
    deal = await run(calc.evaluate, rec)
    if not deal:
        return await cq.answer(t(lang, "unpriced"), show_alert=True)
    text = fmt.recipe_card(deal, calc, meta["seen_at"], await run(market_name, meta["market_id"], lang), lang)
    await show(cq, text, menus.back_to_deals(filt, sort, int(page), lang))


@router.callback_query(F.data.startswith("g:"))
async def cb_gather(cq: CallbackQuery) -> None:
    _, item, filt, sort, page = cq.data.split(":")
    profile, lang = await profile_lang(cq.from_user.id)
    built = await run(service.calculator, profile)
    if not built:
        return await cq.answer()
    calc, meta = built
    found = [g for g in await run(calc.gather_deals) if g.item_id == int(item)]
    if not found:
        return await cq.answer(t(lang, "not_raw"), show_alert=True)
    text = fmt.gather_card(found[0], calc, meta["seen_at"], await run(market_name, meta["market_id"], lang), lang)
    await show(cq, text, menus.back_to_deals(filt, sort, int(page), lang))


# ---------------------------------------------------------------- lookups

def find_item(text: str) -> dict | None:
    with db.pool().connection() as conn:
        if text.isdigit():
            return conn.execute("SELECT * FROM item WHERE id = %s", (int(text),)).fetchone()
        return conn.execute(
            """SELECT * FROM item WHERE lower(name) = lower(%(q)s) OR lower(name_ru) = lower(%(q)s)
               UNION ALL (SELECT * FROM item WHERE name ILIKE %(like)s OR name_ru ILIKE %(like)s
                          ORDER BY length(coalesce(name_ru, name)) LIMIT 1)
               LIMIT 1""",
            {"q": text, "like": f"%{text}%"}).fetchone()


@router.message(Command("price"))
async def cmd_price(message: Message, command: CommandObject) -> None:
    profile, lang = await profile_lang(message.from_user.id)
    q = (command.args or "").strip()
    if not q:
        return await message.answer(t(lang, "price_usage"))
    item = await run(find_item, q)
    if not item:
        return await message.answer(t(lang, "no_item"))
    cat = service.catalog()
    title = cat.item_name(item["id"], lang)
    lines = [f"<b>{escape(title)}</b> (id {item['id']})"]
    market_id = await run(service.resolve_market, profile)
    if market_id:
        prices = await run(db.market_prices, market_id)
        pop = await run(db.popularity, market_id)
        p = prices.get(item["id"])
        if p:
            lines.append(t(lang, "ah_line", typical=fmt.money(p["price"], lang=lang),
                           low=fmt.money(p["min_buyout"], lang=lang), qty=p["quantity"],
                           age=fmt.age(p["seen_at"], lang)))
            if item["id"] in pop:
                lines.append(t(lang, "demand_line", label=fmt.popularity_label(float(pop[item["id"]]["score"]), lang),
                               spd=f"{float(pop[item['id']]['sales_per_day']):g}"))
        else:
            lines.append(t(lang, "not_seen"))
        lines.append(f"<i>{escape(await run(market_name, market_id, lang))}</i>")
    if item["vendor_buy_price"]:
        lines.append(t(lang, "vendor_sells", price=fmt.money(item["vendor_buy_price"], lang=lang)))
    lines.append(t(lang, "vendor_buys", price=fmt.money(item["vendor_sell_price"], lang=lang)))
    makes = cat.by_product.get(item["id"], [])
    if makes:
        lines.append(t(lang, "made_by", list=", ".join(
            f"{prof_name(cat.professions[r.profession], lang)} {r.learn}" for r in makes)))
    uses = cat.by_reagent.get(item["id"], [])
    if uses:
        lines.append(t(lang, "used_in", n=len(uses)))
    await message.answer("\n".join(lines))


@router.message(Command("recipe"))
async def cmd_recipe(message: Message, command: CommandObject) -> None:
    profile, lang = await profile_lang(message.from_user.id)
    q = (command.args or "").strip().lower()
    if not q:
        return await message.answer(t(lang, "recipe_usage"))
    cat = service.catalog()

    def names(r):
        return {r.name.lower(), cat.recipe_name(r, "ru").lower()}

    matches = sorted((r for r in cat.recipes.values() if any(q in n for n in names(r))),
                     key=lambda r: (q not in names(r), len(cat.recipe_name(r, lang))))
    if not matches:
        return await message.answer(t(lang, "no_recipe"))
    built = await run(service.calculator, profile)
    if not built:
        return await message.answer(t(lang, "no_prices"))
    calc, meta = built
    deal: Deal | None = await run(calc.evaluate, matches[0])
    if not deal:
        return await message.answer(t(lang, "recipe_unpriced", name=escape(cat.recipe_name(matches[0], lang))))
    text = fmt.recipe_card(deal, calc, meta["seen_at"], await run(market_name, meta["market_id"], lang), lang)
    if not calc.can_craft(matches[0]):
        text = t(lang, "cant_craft") + text
    await message.answer(text)


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    _, lang = await profile_lang(message.from_user.id)
    markets = await run(db.markets_with_data)
    if not markets:
        return await message.answer(t(lang, "no_prices"))
    lines = [t(lang, "status_head")] + [
        t(lang, "status_line", name=escape(market_label(m, lang)), age=fmt.age(m["taken_at"], lang),
          checked=fmt.age(m.get("checked_at") or m["taken_at"], lang), cut=f"{float(m['ah_cut']):.0%}")
        for m in markets] + [t(lang, "status_note", n=settings.check_every_minutes)]
    await message.answer("\n".join(lines))


# ---------------------------------------------------------------- alerts & settings

@router.callback_query(F.data.startswith("al"))
async def cb_alerts(cq: CallbackQuery) -> None:
    uid = cq.from_user.id
    parts = cq.data.split(":")
    if len(parts) >= 2:
        profile = await run(db.get_profile, uid)
        if parts[1] == "t":
            await run(db.update_profile, uid, alerts_on=not profile["alerts_on"])
        elif parts[1] == "p":
            await run(db.update_profile, uid, alert_min_profit=int(parts[2]) * 10000)
        elif parts[1] == "m":
            await run(db.update_profile, uid, alert_min_margin=int(parts[2]) / 100)
    profile, lang = await profile_lang(uid)
    await show(cq, t(lang, "alerts_text"), menus.alerts(profile, lang))


@router.callback_query(F.data.startswith("st"))
async def cb_settings(cq: CallbackQuery) -> None:
    uid = cq.from_user.id
    parts = cq.data.split(":", 2)
    profile, lang = await profile_lang(uid)
    if len(parts) == 2 and parts[1] == "g":
        await run(db.update_profile, uid, gathered_free=not profile["gathered_free"])
    elif len(parts) == 2 and parts[1] == "f":
        cur = service.faction_of(profile)
        await run(db.update_profile, uid, faction=FACTIONS[(FACTIONS.index(cur) + 1) % len(FACTIONS)
                                                           if cur in FACTIONS else 0], market_id=None)
    elif len(parts) == 2 and parts[1] == "r":
        return await show(cq, t(lang, "pick_ruleset"), menus.rulesets(service.ruleset_of(profile), lang))
    elif len(parts) == 3 and parts[1] == "r" and parts[2] in RULESETS:
        await run(db.update_profile, uid, ruleset=parts[2], market_id=None)
    elif len(parts) == 2 and parts[1] == "l":
        await run(db.update_profile, uid, lang=LANGS[(LANGS.index(lang) + 1) % len(LANGS)])
    elif len(parts) == 2 and parts[1] == "mk":
        markets = await run(db.markets_with_data)
        if not markets:
            return await cq.answer(t(lang, "no_markets"), show_alert=True)
        return await show(cq, t(lang, "pick_market"),
                          menus.markets(markets, await run(service.resolve_market, profile), lang))
    elif len(parts) == 3 and parts[1] == "mk":
        if await run(db.market, parts[2]):
            await run(db.update_profile, uid, market_id=parts[2])
    profile, lang = await profile_lang(uid)
    name = await run(market_name, await run(service.resolve_market, profile), lang)
    await show(cq, t(lang, "settings_text"),
               menus.settings_menu(profile, name, lang, service.ruleset_of(profile), service.faction_of(profile)))


# ---------------------------------------------------------------- manual import

def is_admin(uid: int) -> bool:
    return uid in settings.admin_ids


@router.message(Command("import"))
async def cmd_import(message: Message, command: CommandObject, state: FSMContext, bot: Bot) -> None:
    _, lang = await profile_lang(message.from_user.id)
    if not is_admin(message.from_user.id):
        return await message.answer(t(lang, "admin_only"))
    if message.document:
        return await do_import(message, bot, (command.args or "").strip(), lang)
    await state.set_state(Typing.import_file)
    await state.update_data(market=(command.args or "").strip())
    await message.answer(t(lang, "import_help"))


@router.message(Typing.import_file, F.document)
@router.message(F.document & F.caption.startswith("/import"))
async def doc_import(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    _, lang = await profile_lang(message.from_user.id)
    data = await state.get_data()
    await state.clear()
    market = data.get("market") or (message.caption or "").removeprefix("/import").strip()
    await do_import(message, bot, market, lang)


async def do_import(message: Message, bot: Bot, market: str, lang: str) -> None:
    doc = message.document
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        return await message.answer(t(lang, "too_big"))
    buf = io.BytesIO()
    await bot.download(doc, destination=buf)
    text = buf.getvalue().decode("utf-8-sig", errors="replace")

    def work():
        override = None
        if market:
            override = market_for_file(market)
            existing = db.market(override[0])
            if existing:
                override = (existing["id"], existing["name"])
        data, problems = market_data_from_text(text, doc.file_name or "manual.csv", db.item_name_index(), override)
        if data.prices:
            from app.scraper import store
            store(data)
        return data, problems

    data, problems = await run(work)
    msg = t(lang, "imported", n=len(data.prices), name=escape(data.name), id=data.market_id)
    if problems:
        msg += t(lang, "skipped", n=len(problems), list="\n".join(escape(p) for p in problems[:5]))
    await message.answer(msg)
