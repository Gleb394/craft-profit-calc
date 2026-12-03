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
from app.calc.profit import FILTERS, SORTS, Deal
from app.config import settings
from app.prices.csv_import import market_data_from_text

log = logging.getLogger(__name__)
router = Router()

HELP = (
    "<b>Craft profit bot</b>\n"
    "Pick your professions and skill, then tap <b>Find deals</b> to see what is worth crafting "
    "on the auction house right now. Popular items come first, then the biggest profit.\n\n"
    "/deals – your deals\n"
    "/setprof alchemy 88 – set a skill (0–300)\n"
    "/price Peacebloom – AH price of an item\n"
    "/recipe Major Healing Potion – one recipe in detail\n"
    "/status – when prices were last updated\n"
    "/import – (admin) send a price CSV"
)


class Typing(StatesGroup):
    skill = State()
    import_file = State()


def run(fn, *args, **kwargs):
    return asyncio.to_thread(fn, *args, **kwargs)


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
    cat = service.catalog()
    return list(cat.professions.values())


def match_profession(text: str) -> dict | None:
    t = text.strip().lower().replace(" ", "_")
    for p in profession_list():
        if p["id"] == t or p["name"].lower().replace(" ", "_") == t:
            return p
    starts = [p for p in profession_list() if p["id"].startswith(t) or p["name"].lower().startswith(t)]
    return starts[0] if len(starts) == 1 else None


def profile_summary(profile: dict) -> str:
    cat = service.catalog()
    if not profile["skills"]:
        return "No professions yet. Tap <b>🧪 My professions</b> to add yours."
    parts = [f"{escape(cat.professions[p]['name'])} {s}" for p, s in sorted(profile["skills"].items())
             if p in cat.professions]
    return "Your professions: " + ", ".join(parts)


async def check_slot(uid: int, prof_id: str) -> str | None:
    """Max two primary professions (crafting + gathering)."""
    profile = await run(db.get_profile, uid)
    cat = service.catalog()
    prof = cat.professions[prof_id]
    if not menus.is_primary(prof) or prof_id in profile["skills"]:
        return None
    primaries = [p for p in profile["skills"] if menus.is_primary(cat.professions[p])]
    if len(primaries) >= 2:
        names = " and ".join(cat.professions[p]["name"] for p in primaries)
        return f"You already have two primary professions ({names}). Remove one first."
    return None


# ---------------------------------------------------------------- main menu

@router.message(CommandStart())
@router.message(Command("menu"))
async def start(message: Message, state: FSMContext) -> None:
    await state.clear()
    profile = await run(db.get_profile, message.from_user.id)
    await message.answer(HELP + "\n\n" + profile_summary(profile), reply_markup=menus.main_menu())


@router.message(Command("help"))
async def help_(message: Message) -> None:
    await message.answer(HELP)


@router.callback_query(F.data == "m")
async def cb_main(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    profile = await run(db.get_profile, cq.from_user.id)
    await show(cq, profile_summary(profile), menus.main_menu())


@router.callback_query(F.data == "noop")
async def cb_noop(cq: CallbackQuery) -> None:
    await cq.answer()


# ---------------------------------------------------------------- professions

@router.callback_query(F.data == "pl")
async def cb_professions(cq: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    profile = await run(db.get_profile, cq.from_user.id)
    await show(cq, "Pick a profession to set its skill (0–300). Up to two primary professions, "
                   "plus Cooking and First Aid.", menus.professions(profession_list(), profile["skills"]))


async def show_keypad(target, uid: int, prof_id: str, value: int | None = None) -> None:
    profile = await run(db.get_profile, uid)
    saved = profile["skills"].get(prof_id)
    value = value if value is not None else (saved if saved is not None else 1)
    name = service.catalog().professions[prof_id]["name"]
    note = f"saved: {saved}" if saved is not None else "not saved yet"
    await show(target, f"<b>{escape(name)}</b> skill: <b>{value}</b> ({note})",
               menus.keypad(prof_id, value, saved is not None))


@router.callback_query(F.data.startswith("p:"))
async def cb_prof(cq: CallbackQuery) -> None:
    prof_id = cq.data[2:]
    if prof_id not in service.catalog().professions:
        return await cq.answer("Unknown profession")
    await show_keypad(cq, cq.from_user.id, prof_id)


@router.callback_query(F.data.startswith("lv:"))
async def cb_level(cq: CallbackQuery) -> None:
    _, prof_id, n = cq.data.split(":")
    await show_keypad(cq, cq.from_user.id, prof_id, max(0, min(300, int(n))))


@router.callback_query(F.data.startswith("ls:"))
async def cb_save(cq: CallbackQuery) -> None:
    _, prof_id, n = cq.data.split(":")
    problem = await check_slot(cq.from_user.id, prof_id)
    if problem:
        return await cq.answer(problem, show_alert=True)
    await run(db.set_skill, cq.from_user.id, prof_id, int(n))
    profile = await run(db.get_profile, cq.from_user.id)
    await cq.answer("Saved")
    await show(cq, "Saved. " + profile_summary(profile), menus.professions(profession_list(), profile["skills"]))


@router.callback_query(F.data.startswith("lr:"))
async def cb_remove(cq: CallbackQuery) -> None:
    prof_id = cq.data[3:]
    await run(db.remove_profession, cq.from_user.id, prof_id)
    profile = await run(db.get_profile, cq.from_user.id)
    await show(cq, "Removed. " + profile_summary(profile), menus.professions(profession_list(), profile["skills"]))


@router.callback_query(F.data.startswith("lt:"))
async def cb_type(cq: CallbackQuery, state: FSMContext) -> None:
    prof_id = cq.data[3:]
    await state.set_state(Typing.skill)
    await state.update_data(prof=prof_id)
    name = service.catalog().professions[prof_id]["name"]
    await show(cq, f"Send your <b>{escape(name)}</b> skill as a number from 0 to 300.",
               menus.kb([[menus.B(text="⬅️ Cancel", callback_data=f"p:{prof_id}")]]))


@router.message(Typing.skill)
async def typed_skill(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text.isdigit() or not 0 <= int(text) <= 300:
        return await message.answer("Please send a whole number from 0 to 300.")
    prof_id = (await state.get_data())["prof"]
    problem = await check_slot(message.from_user.id, prof_id)
    await state.clear()
    if problem:
        return await message.answer(problem, reply_markup=menus.main_menu())
    await run(db.set_skill, message.from_user.id, prof_id, int(text))
    profile = await run(db.get_profile, message.from_user.id)
    await message.answer("Saved. " + profile_summary(profile),
                         reply_markup=menus.professions(profession_list(), profile["skills"]))


@router.message(Command("setprof"))
async def cmd_setprof(message: Message, command: CommandObject) -> None:
    args = (command.args or "").rsplit(maxsplit=1)
    if len(args) != 2 or not args[1].isdigit():
        return await message.answer("Usage: /setprof alchemy 88")
    prof = match_profession(args[0])
    skill = int(args[1])
    if not prof:
        names = ", ".join(p["id"] for p in profession_list())
        return await message.answer(f"Unknown profession. Choose one of: {names}")
    if not 0 <= skill <= 300:
        return await message.answer("Skill must be between 0 and 300.")
    problem = await check_slot(message.from_user.id, prof["id"])
    if problem:
        return await message.answer(problem)
    await run(db.set_skill, message.from_user.id, prof["id"], skill)
    profile = await run(db.get_profile, message.from_user.id)
    await message.answer("Saved. " + profile_summary(profile), reply_markup=menus.main_menu())


# ---------------------------------------------------------------- deals

def market_name(market_id: str | None) -> str:
    m = db.market(market_id) if market_id else None
    return m["name"] if m else "no prices yet"


NO_PRICES = ("No auction prices yet. The scraper fills them in on its first run; an admin can also "
             "send a price CSV with /import. See /status.")


async def render_deals(target, uid: int, filt: str, sort: str, page: int) -> None:
    profile = await run(db.get_profile, uid)
    if not profile["skills"]:
        return await show(target, profile_summary(profile), menus.main_menu())
    res = await run(service.results, profile, filt, sort)
    if res is None:
        return await show(target, NO_PRICES, menus.main_menu())
    rows, meta = res
    calc, _ = await run(service.calculator, profile)
    name = await run(market_name, meta["market_id"])
    pages = max(1, (len(rows) + menus.PAGE_SIZE - 1) // menus.PAGE_SIZE)
    page = min(page, pages - 1)
    head = (f"<b>{FILTERS[filt]}</b> · sorted by {SORTS[sort].lower()} · {len(rows)} found\n"
            f"<i>{escape(name)}, prices from {fmt.age(meta['seen_at'])}</i>\n")
    body = [fmt.deal_line(n, d, calc) for n, d in
            enumerate(rows[page * menus.PAGE_SIZE:(page + 1) * menus.PAGE_SIZE], start=page * menus.PAGE_SIZE + 1)]
    if not body:
        body = ["Nothing here right now. Try another filter, or check back after the next price update."]
    legend = "\n🟧🟨 skill-up · ⚠️ rarely sells · 🏪 vendor only"
    await show(target, head + "\n" + "\n".join(body) + "\n" + legend, menus.deals(rows, filt, sort, page))


@router.callback_query(F.data.startswith("d:"))
async def cb_deals(cq: CallbackQuery) -> None:
    _, filt, sort, page = cq.data.split(":")
    if filt not in FILTERS or sort not in SORTS:
        return await cq.answer()
    await render_deals(cq, cq.from_user.id, filt, sort, int(page))


@router.message(Command("deals"))
async def cmd_deals(message: Message) -> None:
    await render_deals(message, message.from_user.id, "a", "p", 0)


@router.callback_query(F.data.startswith("r:"))
async def cb_recipe(cq: CallbackQuery) -> None:
    _, rid, filt, sort, page = cq.data.split(":")
    profile = await run(db.get_profile, cq.from_user.id)
    built = await run(service.calculator, profile)
    rec = service.catalog().recipes.get(rid)
    if not built or not rec:
        return await cq.answer("Not available any more")
    calc, meta = built
    deal = await run(calc.evaluate, rec)
    if not deal:
        return await cq.answer("Some reagents have no price right now", show_alert=True)
    text = fmt.recipe_card(deal, calc, meta["seen_at"], await run(market_name, meta["market_id"]))
    await show(cq, text, menus.back_to_deals(filt, sort, int(page)))


@router.callback_query(F.data.startswith("g:"))
async def cb_gather(cq: CallbackQuery) -> None:
    _, item, filt, sort, page = cq.data.split(":")
    profile = await run(db.get_profile, cq.from_user.id)
    built = await run(service.calculator, profile)
    if not built:
        return await cq.answer()
    calc, meta = built
    found = [g for g in await run(calc.gather_deals) if g.item_id == int(item)]
    if not found:
        return await cq.answer("Not a raw-sale deal any more", show_alert=True)
    text = fmt.gather_card(found[0], calc, meta["seen_at"], await run(market_name, meta["market_id"]))
    await show(cq, text, menus.back_to_deals(filt, sort, int(page)))


# ---------------------------------------------------------------- lookups

def find_item(text: str) -> dict | None:
    with db.pool().connection() as conn:
        if text.isdigit():
            return conn.execute("SELECT * FROM item WHERE id = %s", (int(text),)).fetchone()
        return conn.execute(
            """SELECT * FROM item WHERE lower(name) = lower(%(q)s)
               UNION ALL (SELECT * FROM item WHERE name ILIKE %(like)s ORDER BY length(name) LIMIT 1)
               LIMIT 1""",
            {"q": text, "like": f"%{text}%"}).fetchone()


@router.message(Command("price"))
async def cmd_price(message: Message, command: CommandObject) -> None:
    q = (command.args or "").strip()
    if not q:
        return await message.answer("Usage: /price Peacebloom")
    item = await run(find_item, q)
    if not item:
        return await message.answer("No item by that name in the recipe data.")
    profile = await run(db.get_profile, message.from_user.id)
    market_id = await run(service.resolve_market, profile)
    lines = [f"<b>{escape(item['name'])}</b> (id {item['id']})"]
    if market_id:
        prices = await run(db.market_prices, market_id)
        pop = await run(db.popularity, market_id)
        p = prices.get(item["id"])
        if p:
            lines.append(f"AH: {fmt.money(p['price'])} typical, {fmt.money(p['min_buyout'])} lowest, "
                         f"{p['quantity']} listed ({fmt.age(p['seen_at'])})")
            if item["id"] in pop:
                lines.append(f"Demand: {fmt.popularity_label(float(pop[item['id']]['score']))}, "
                             f"~{float(pop[item['id']]['sales_per_day']):g} sold/day")
        else:
            lines.append("Not seen on the AH in the last day.")
        lines.append(f"<i>{escape(await run(market_name, market_id))}</i>")
    if item["vendor_buy_price"]:
        lines.append(f"Vendors sell it for {fmt.money(item['vendor_buy_price'])}")
    lines.append(f"Vendors buy it for {fmt.money(item['vendor_sell_price'])}")
    cat = service.catalog()
    makes = cat.by_product.get(item["id"], [])
    if makes:
        lines.append("Made by: " + ", ".join(
            f"{cat.professions[r.profession]['name']} {r.learn}" for r in makes))
    uses = cat.by_reagent.get(item["id"], [])
    if uses:
        lines.append(f"Used in {len(uses)} recipes")
    await message.answer("\n".join(lines))


@router.message(Command("recipe"))
async def cmd_recipe(message: Message, command: CommandObject) -> None:
    q = (command.args or "").strip().lower()
    if not q:
        return await message.answer("Usage: /recipe Major Healing Potion")
    cat = service.catalog()
    matches = sorted((r for r in cat.recipes.values() if q in r.name.lower()),
                     key=lambda r: (r.name.lower() != q, len(r.name)))
    if not matches:
        return await message.answer("No recipe by that name.")
    profile = await run(db.get_profile, message.from_user.id)
    built = await run(service.calculator, profile)
    if not built:
        return await message.answer(NO_PRICES)
    calc, meta = built
    deal: Deal | None = await run(calc.evaluate, matches[0])
    if not deal:
        return await message.answer(f"{escape(matches[0].name)}: some reagents have no price right now.")
    text = fmt.recipe_card(deal, calc, meta["seen_at"], await run(market_name, meta["market_id"]))
    if not calc.can_craft(matches[0]):
        text = "⚠️ You can't craft this yet with your saved skills.\n\n" + text
    await message.answer(text)


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    markets = await run(db.markets_with_data)
    if not markets:
        return await message.answer(NO_PRICES)
    lines = ["<b>Price data</b>"] + [
        f"• {escape(m['name'])} ({m['id']}): {fmt.age(m['taken_at'])}, cut {float(m['ah_cut']):.0%}"
        for m in markets]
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
    profile = await run(db.get_profile, uid)
    await show(cq, "<b>Alerts</b>\nAfter each price update I message you new crafts that beat both "
                   "limits and sell reasonably well (top 5).", menus.alerts(profile))


@router.callback_query(F.data.startswith("st"))
async def cb_settings(cq: CallbackQuery) -> None:
    uid = cq.from_user.id
    parts = cq.data.split(":", 2)
    profile = await run(db.get_profile, uid)
    if len(parts) == 2 and parts[1] == "g":
        await run(db.update_profile, uid, gathered_free=not profile["gathered_free"])
    elif len(parts) == 2 and parts[1] == "mk":
        markets = await run(db.markets_with_data)
        if not markets:
            return await cq.answer("No auction houses have prices yet", show_alert=True)
        return await show(cq, "Pick your auction house (region, ruleset and faction).",
                          menus.markets(markets, await run(service.resolve_market, profile)))
    elif len(parts) == 3 and parts[1] == "mk":
        if await run(db.market, parts[2]):
            await run(db.update_profile, uid, market_id=parts[2])
    profile = await run(db.get_profile, uid)
    name = await run(market_name, await run(service.resolve_market, profile))
    await show(cq, "<b>Settings</b>\n“Count gathered mats as free”: when on, herbs, ore and leather you "
                   "can gather yourself cost nothing in the profit maths. When off, they are valued at "
                   "the AH price (what you give up by not selling them).", menus.settings_menu(profile, name))


# ---------------------------------------------------------------- manual import

def is_admin(uid: int) -> bool:
    return uid in settings.admin_ids


@router.message(Command("import"))
async def cmd_import(message: Message, command: CommandObject, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return await message.answer("Only admins (ADMIN_IDS in .env) can import prices.")
    if message.document:
        return await do_import(message, bot, (command.args or "").strip())
    await state.set_state(Typing.import_file)
    await state.update_data(market=(command.args or "").strip())
    await message.answer(
        "Send a CSV file with columns <code>item,price,quantity</code> (item = id or English name, "
        "price per unit like <code>1g 20s</code>), or an Auctionator.lua file.\n"
        "Prices go into the market named after the file (eu-111.csv → eu-111), "
        "or the one you gave: /import eu-111")


@router.message(Typing.import_file, F.document)
@router.message(F.document & F.caption.startswith("/import"))
async def doc_import(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    await state.clear()
    market = data.get("market") or (message.caption or "").removeprefix("/import").strip()
    await do_import(message, bot, market)


async def do_import(message: Message, bot: Bot, market: str) -> None:
    doc = message.document
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        return await message.answer("That file is too big (20 MB max).")
    buf = io.BytesIO()
    await bot.download(doc, destination=buf)
    text = buf.getvalue().decode("utf-8-sig", errors="replace")

    def work():
        with db.pool().connection() as conn:
            names = {r["name"].lower(): r["id"] for r in conn.execute("SELECT id, name FROM item")}
        override = None
        if market:
            from app.prices.csv_import import market_for_file
            override = market_for_file(market)
            existing = db.market(override[0])
            if existing:
                override = (existing["id"], existing["name"])
        data, problems = market_data_from_text(text, doc.file_name or "manual.csv", names, override)
        if data.prices:
            from app.scraper import store
            store(data)
        return data, problems

    data, problems = await run(work)
    msg = f"Imported {len(data.prices)} items into <b>{escape(data.name)}</b> ({data.market_id})."
    if problems:
        msg += f"\n{len(problems)} lines skipped, first ones:\n" + "\n".join(escape(p) for p in problems[:5])
    await message.answer(msg)
