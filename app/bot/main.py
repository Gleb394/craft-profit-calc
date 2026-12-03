"""Bot entry point: python -m app.bot.main  (long polling, no open ports needed)."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from app import db, service
from app.bot import format as fmt
from app.bot.handlers import router
from app.bot.i18n import norm, t
from app.calc.profit import select
from app.config import settings

log = logging.getLogger("bot")
ALERT_CHECK_SECONDS = 300


def pending_alerts() -> list[tuple[int, int, str]]:
    """(user, scrape id, message) for every user with alerts on and a newer price scan."""
    out = []
    for profile in db.alert_users():
        if not profile["skills"]:
            continue
        built = service.calculator(profile)
        if not built:
            continue
        calc, meta = built
        if meta["scrape_id"] <= profile["last_alert_scrape"]:
            continue
        min_margin = float(profile["alert_min_margin"])
        hits = [d for d in select(calc, "a", "p")
                if d.profit >= profile["alert_min_profit"] and d.margin >= min_margin and not d.slow][:5]
        text = ""
        if hits:
            lang = norm(profile.get("lang"))
            text = t(lang, "alert_msg", list="\n".join(
                fmt.deal_line(n, d, calc, lang) for n, d in enumerate(hits, start=1)))
        out.append((profile["tg_user_id"], meta["scrape_id"], text))
    return out


async def alert_loop(bot: Bot) -> None:
    while True:
        await asyncio.sleep(ALERT_CHECK_SECONDS)
        try:
            for uid, scrape_id, text in await asyncio.to_thread(pending_alerts):
                if text:
                    try:
                        await bot.send_message(uid, text)
                    except Exception as e:  # user blocked the bot, etc.
                        log.warning("alert to %s failed: %s", uid, e)
                await asyncio.to_thread(db.update_profile, uid, last_alert_scrape=scrape_id)
        except Exception:
            log.exception("alert check failed")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not settings.bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set (see .env.example)")
    await asyncio.to_thread(db.prepare)
    await asyncio.to_thread(service.catalog)

    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="deals", description="Выгодный крафт для твоих профессий"),
        BotCommand(command="setprof", description="Задать навык, напр. /setprof алхимия 88"),
        BotCommand(command="price", description="Цена предмета, напр. /price Мироцвет"),
        BotCommand(command="recipe", description="Рецепт подробно"),
        BotCommand(command="status", description="Когда обновлялись цены"),
    ])
    await bot.set_my_commands([
        BotCommand(command="start", description="Main menu"),
        BotCommand(command="deals", description="Profitable crafts for your professions"),
        BotCommand(command="setprof", description="Set a skill, e.g. /setprof alchemy 88"),
        BotCommand(command="price", description="Item price, e.g. /price Peacebloom"),
        BotCommand(command="recipe", description="One recipe in detail"),
        BotCommand(command="status", description="When prices were last updated"),
    ], language_code="en")
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(alert_loop(bot))
    log.info("bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
