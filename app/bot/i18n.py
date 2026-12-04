"""Bot texts in Russian (default) and English. Use t(lang, key, **values)."""
from __future__ import annotations

LANGS = ("ru", "en")
DEFAULT_LANG = "ru"

PROFESSIONS_RU = {
    "alchemy": "Алхимия", "blacksmithing": "Кузнечное дело", "enchanting": "Наложение чар",
    "engineering": "Инженерное дело", "leatherworking": "Кожевничество", "tailoring": "Портняжное дело",
    "mining": "Горное дело", "herbalism": "Травничество", "skinning": "Снятие шкур",
    "cooking": "Кулинария", "first_aid": "Первая помощь", "fishing": "Рыбная ловля",
}

RULESETS = ("pvp", "normal", "rp", "rp_pvp", "hardcore")
FACTIONS = ("alliance", "horde", "neutral")

TEXT: dict[str, dict[str, str]] = {
    "ruleset.pvp": {"ru": "PvP", "en": "PvP"},
    "ruleset.normal": {"ru": "Обычный", "en": "Normal"},
    "ruleset.rp": {"ru": "RP", "en": "RP"},
    "ruleset.rp_pvp": {"ru": "RP-PvP", "en": "RP-PvP"},
    "ruleset.hardcore": {"ru": "Хардкор", "en": "Hardcore"},
    "faction.alliance": {"ru": "Альянс", "en": "Alliance"},
    "faction.horde": {"ru": "Орда", "en": "Horde"},
    "faction.neutral": {"ru": "Черноводье (нейтр., 15%)", "en": "Blackwater (neutral, 15%)"},
    "faction.short.alliance": {"ru": "🔵 Альянс", "en": "🔵 Alliance"},
    "faction.short.horde": {"ru": "🔴 Орда", "en": "🔴 Horde"},
    "faction.short.neutral": {"ru": "⚪ Нейтр.", "en": "⚪ Neutral"},
    "set_ruleset": {"ru": "🌍 Тип мира: {name}", "en": "🌍 Ruleset: {name}"},
    "set_faction": {"ru": "⚔️ Фракция: {name}", "en": "⚔️ Faction: {name}"},
    "set_other_market": {"ru": "🏛 Другой аукцион (CSV)…", "en": "🏛 Other auction house (CSV)…"},
    "pick_ruleset": {"ru": "Выбери тип мира, на котором играешь. В WoW Forever нет серверов: аукцион общий "
                           "для региона, типа мира и фракции.",
                     "en": "Pick the ruleset you play on. WoW Forever has no realms: one auction house is "
                           "shared per region, ruleset and faction."},
    "no_house": {"ru": "Для {ruleset} · {faction} цен пока нет, показываю {market}.",
                 "en": "No prices for {ruleset} · {faction} yet, showing {market}."},
    "help": {
        "ru": ("<b>Бот выгодного крафта</b>\n"
               "Выбери свои профессии и уровень навыка, затем нажми <b>Найти сделки</b>: я покажу, что "
               "сейчас выгодно крафтить для аукциона. Сначала то, что хорошо продаётся, потом самая большая прибыль.\n\n"
               "/deals – твои сделки\n"
               "/setprof алхимия 88 – задать навык (0–300)\n"
               "/price Мироцвет – цена предмета на аукционе\n"
               "/recipe Большое лечебное зелье – рецепт подробно\n"
               "/status – когда обновлялись цены\n"
               "/import – (админ) загрузить CSV с ценами"),
        "en": ("<b>Craft profit bot</b>\n"
               "Pick your professions and skill, then tap <b>Find deals</b> to see what is worth crafting "
               "on the auction house right now. Popular items come first, then the biggest profit.\n\n"
               "/deals – your deals\n"
               "/setprof alchemy 88 – set a skill (0–300)\n"
               "/price Peacebloom – AH price of an item\n"
               "/recipe Major Healing Potion – one recipe in detail\n"
               "/status – when prices were last updated\n"
               "/import – (admin) send a price CSV"),
    },
    "menu.profs": {"ru": "🧪 Мои профессии", "en": "🧪 My professions"},
    "menu.deals": {"ru": "💰 Найти сделки", "en": "💰 Find deals"},
    "menu.alerts": {"ru": "🔔 Оповещения", "en": "🔔 Alerts"},
    "menu.settings": {"ru": "⚙️ Настройки", "en": "⚙️ Settings"},
    "back": {"ru": "⬅️ Назад", "en": "⬅️ Back"},
    "back.menu": {"ru": "⬅️ Меню", "en": "⬅️ Menu"},
    "back.deals": {"ru": "⬅️ К сделкам", "en": "⬅️ Back to deals"},
    "cancel": {"ru": "⬅️ Отмена", "en": "⬅️ Cancel"},
    "save": {"ru": "💾 Сохранить", "en": "💾 Save"},
    "remove": {"ru": "🗑 Удалить", "en": "🗑 Remove"},
    "type_number": {"ru": "⌨️ Ввести число", "en": "⌨️ Type a number"},
    "no_profs": {"ru": "Профессий пока нет. Нажми <b>🧪 Мои профессии</b>, чтобы добавить свои.",
                 "en": "No professions yet. Tap <b>🧪 My professions</b> to add yours."},
    "your_profs": {"ru": "Твои профессии: {list}", "en": "Your professions: {list}"},
    "pick_prof": {"ru": "Выбери профессию, чтобы задать навык (0–300). Не больше двух основных профессий, "
                        "плюс Кулинария и Первая помощь.",
                  "en": "Pick a profession to set its skill (0–300). Up to two primary professions, "
                        "plus Cooking and First Aid."},
    "unknown_prof": {"ru": "Неизвестная профессия", "en": "Unknown profession"},
    "skill_screen": {"ru": "<b>{name}</b>, навык: <b>{value}</b> ({note})",
                     "en": "<b>{name}</b> skill: <b>{value}</b> ({note})"},
    "saved_note": {"ru": "сохранено: {value}", "en": "saved: {value}"},
    "not_saved": {"ru": "ещё не сохранено", "en": "not saved yet"},
    "saved": {"ru": "Сохранено. ", "en": "Saved. "},
    "saved_short": {"ru": "Сохранено", "en": "Saved"},
    "removed": {"ru": "Удалено. ", "en": "Removed. "},
    "send_skill": {"ru": "Отправь навык <b>{name}</b> числом от 0 до 300.",
                   "en": "Send your <b>{name}</b> skill as a number from 0 to 300."},
    "bad_number": {"ru": "Отправь целое число от 0 до 300.", "en": "Please send a whole number from 0 to 300."},
    "two_primaries": {"ru": "У тебя уже две основные профессии ({names}). Сначала удали одну.",
                      "en": "You already have two primary professions ({names}). Remove one first."},
    "and": {"ru": " и ", "en": " and "},
    "setprof_usage": {"ru": "Пример: /setprof алхимия 88", "en": "Usage: /setprof alchemy 88"},
    "setprof_unknown": {"ru": "Неизвестная профессия. Варианты: {names}",
                        "en": "Unknown profession. Choose one of: {names}"},
    "skill_range": {"ru": "Навык должен быть от 0 до 300.", "en": "Skill must be between 0 and 300."},
    "no_prices": {"ru": "Цен с аукциона пока нет. Сборщик цен заполнит их при первом запуске; админ также "
                        "может загрузить CSV через /import. См. /status.",
                  "en": "No auction prices yet. The scraper fills them in on its first run; an admin can also "
                        "send a price CSV with /import. See /status."},
    "no_market": {"ru": "цен пока нет", "en": "no prices yet"},
    "filter.a": {"ru": "Все", "en": "All"},
    "filter.c": {"ru": "Крафт и продажа", "en": "Craft & sell"},
    "filter.s": {"ru": "Прокачка", "en": "Skill-ups"},
    "filter.g": {"ru": "Сбор и продажа", "en": "Gather & sell"},
    "sort.p": {"ru": "Популярные", "en": "Popular"},
    "sort.f": {"ru": "Прибыль", "en": "Profit"},
    "sort.m": {"ru": "Прибыль %", "en": "Profit %"},
    "deals_head": {"ru": "<b>{filter}</b> · сортировка: {sort} · найдено {n}\n<i>{market}, цены {age}</i>\n",
                   "en": "<b>{filter}</b> · sorted by {sort} · {n} found\n<i>{market}, prices from {age}</i>\n"},
    "deals_empty": {"ru": "Сейчас ничего нет. Попробуй другой фильтр или загляни после следующего обновления цен.",
                    "en": "Nothing here right now. Try another filter, or check back after the next price update."},
    "legend": {"ru": "\n🟧🟨 прокачка · ⚠️ плохо продаётся · 🏪 только торговцу",
               "en": "\n🟧🟨 skill-up · ⚠️ rarely sells · 🏪 vendor only"},
    "gone": {"ru": "Уже недоступно", "en": "Not available any more"},
    "unpriced": {"ru": "У некоторых реагентов сейчас нет цены", "en": "Some reagents have no price right now"},
    "not_raw": {"ru": "Уже невыгодно продавать сырьём", "en": "Not a raw-sale deal any more"},
    "price_usage": {"ru": "Пример: /price Мироцвет", "en": "Usage: /price Peacebloom"},
    "no_item": {"ru": "Такого предмета нет в данных рецептов.", "en": "No item by that name in the recipe data."},
    "ah_line": {"ru": "Аукцион: обычно {typical}, минимум {low}, выставлено {qty} ({age})",
                "en": "AH: {typical} typical, {low} lowest, {qty} listed ({age})"},
    "demand_line": {"ru": "Спрос: {label}, ~{spd} продаж в день", "en": "Demand: {label}, ~{spd} sold/day"},
    "not_seen": {"ru": "За последние сутки на аукционе не было.", "en": "Not seen on the AH in the last day."},
    "vendor_sells": {"ru": "Торговцы продают за {price}", "en": "Vendors sell it for {price}"},
    "vendor_buys": {"ru": "Торговцы покупают за {price}", "en": "Vendors buy it for {price}"},
    "made_by": {"ru": "Создаётся: {list}", "en": "Made by: {list}"},
    "used_in": {"ru": "Используется в {n} рецептах", "en": "Used in {n} recipes"},
    "recipe_usage": {"ru": "Пример: /recipe Большое лечебное зелье", "en": "Usage: /recipe Major Healing Potion"},
    "no_recipe": {"ru": "Такого рецепта нет.", "en": "No recipe by that name."},
    "recipe_unpriced": {"ru": "{name}: у некоторых реагентов сейчас нет цены.",
                        "en": "{name}: some reagents have no price right now."},
    "cant_craft": {"ru": "⚠️ С твоими сохранёнными навыками это пока не скрафтить.\n\n",
                   "en": "⚠️ You can't craft this yet with your saved skills.\n\n"},
    "status_head": {"ru": "<b>Данные о ценах</b>", "en": "<b>Price data</b>"},
    "status_line": {"ru": "• {name}: цены {age}, проверено {checked}, комиссия {cut}",
                    "en": "• {name}: prices from {age}, checked {checked}, cut {cut}"},
    "status_note": {"ru": "<i>Blizzard обновляет цены примерно раз в час; бот проверяет каждые {n} мин.</i>",
                    "en": "<i>Blizzard publishes new prices about once an hour; the bot checks every {n} min.</i>"},
    "alerts_text": {"ru": "<b>Оповещения</b>\nПосле каждого обновления цен я пришлю новые рецепты, которые проходят "
                          "оба порога и нормально продаются (топ 5).",
                    "en": "<b>Alerts</b>\nAfter each price update I message you new crafts that beat both "
                          "limits and sell reasonably well (top 5)."},
    "alerts_on": {"ru": "🔔 Вкл", "en": "🔔 On"},
    "alerts_off": {"ru": "🔕 Выкл", "en": "🔕 Off"},
    "min_profit": {"ru": "Мин. прибыль: {cur}з ➡ {nxt}з", "en": "Min profit: {cur}g ➡ {nxt}g"},
    "min_margin": {"ru": "Мин. маржа: {cur}% ➡ {nxt}%", "en": "Min margin: {cur}% ➡ {nxt}%"},
    "alert_msg": {"ru": "🔔 <b>Новые сделки после обновления цен</b>\n{list}\n/deals – подробнее",
                  "en": "🔔 <b>New deals after the latest price update</b>\n{list}\n/deals for details"},
    "settings_text": {"ru": "<b>Настройки</b>\n«Свои материалы бесплатно»: если включено, травы, руда и кожа, которые "
                            "ты можешь собрать сам, ничего не стоят в расчёте. Если выключено, они считаются по цене "
                            "аукциона (то, что ты теряешь, не продав их).",
                      "en": "<b>Settings</b>\n“Count gathered mats as free”: when on, herbs, ore and leather you "
                            "can gather yourself cost nothing in the profit maths. When off, they are valued at "
                            "the AH price (what you give up by not selling them)."},
    "set_market": {"ru": "🏛 Аукцион: {name}", "en": "🏛 Auction house: {name}"},
    "set_free": {"ru": "{mark} Свои материалы бесплатно", "en": "{mark} Count my gathered mats as free"},
    "set_lang": {"ru": "🌐 Язык: Русский", "en": "🌐 Language: English"},
    "pick_market": {"ru": "Выбери свой аукцион (регион, тип мира и фракция).",
                    "en": "Pick your auction house (region, ruleset and faction)."},
    "no_markets": {"ru": "Пока ни у одного аукциона нет цен", "en": "No auction houses have prices yet"},
    "admin_only": {"ru": "Импортировать цены могут только админы (ADMIN_IDS в .env).",
                   "en": "Only admins (ADMIN_IDS in .env) can import prices."},
    "import_help": {"ru": "Отправь CSV-файл с колонками <code>item,price,quantity</code> (item = id или название, "
                          "цена за штуку, например <code>1g 20s</code>) или файл Auctionator.lua.\n"
                          "Цены попадут в рынок по имени файла (eu-111.csv → eu-111) или в указанный: /import eu-111",
                    "en": "Send a CSV file with columns <code>item,price,quantity</code> (item = id or name, "
                          "price per unit like <code>1g 20s</code>), or an Auctionator.lua file.\n"
                          "Prices go into the market named after the file (eu-111.csv → eu-111), "
                          "or the one you gave: /import eu-111"},
    "too_big": {"ru": "Файл слишком большой (максимум 20 МБ).", "en": "That file is too big (20 MB max)."},
    "imported": {"ru": "Загружено {n} предметов в <b>{name}</b> ({id}).",
                 "en": "Imported {n} items into <b>{name}</b> ({id})."},
    "skipped": {"ru": "\nПропущено строк: {n}, первые:\n{list}", "en": "\n{n} lines skipped, first ones:\n{list}"},
    # recipe card
    "card.head": {"ru": "{emoji} {prof} · с {learn} · {icon} {skill}", "en": "{emoji} {prof} · from {learn} · {icon} {skill}"},
    "card.learn_where": {"ru": "Выучить: {source}", "en": "Learn: {source}"},
    "card.makes": {"ru": " · выходит {made} шт.", "en": " · makes {made}"},
    "card.estimated": {"ru": " (примерно)", "en": " (estimated)"},
    "card.reagents": {"ru": "<b>Что нужно</b>", "en": "<b>You need</b>"},
    "card.per_unit": {"ru": "по {unit}", "en": "{unit} each"},
    "card.opt_ah": {"ru": "аукцион {price}", "en": "AH {price}"},
    "card.opt_vendor": {"ru": "торговец {price}", "en": "vendor {price}"},
    "card.opt_craft": {"ru": "скрафтить {price}", "en": "craft {price}"},
    "card.opt_gather": {"ru": "добываешь сам ({prof})", "en": "you gather it ({prof})"},
    "card.opt_gather_ah": {"ru": "добываешь сам", "en": "you gather it"},
    "card.no_ah": {"ru": "на аукционе нет", "en": "not on AH"},
    "card.pricey": {"ru": "⚠️ дорого на аукционе", "en": "⚠️ pricey on AH"},
    "card.pricey_usual": {"ru": "⚠️ дороже обычного ({usual})", "en": "⚠️ above usual ({usual})"},
    "card.sellers": {"ru": "🏪 {list}", "en": "🏪 {list}"},
    "card.more_sellers": {"ru": " и ещё {n}", "en": " and {n} more"},
    "card.cost": {"ru": "Реагенты: <b>{cost}</b>", "en": "Reagents: <b>{cost}</b>"},
    "card.sale": {"ru": "Продажа: {gross}", "en": "Sale: {gross}"},
    "card.sale_qty": {"ru": "Продажа: {unit} × {qty} = {gross}", "en": "Sale: {unit} × {qty} = {gross}"},
    "card.vendor_only": {"ru": " (торговцу, на аукционе нет)", "en": " (to a vendor, not on AH)"},
    "card.cut": {"ru": ", комиссия {pct} −{cut}", "en": ", AH cut {pct} −{cut}"},
    "card.profit": {"ru": "Прибыль: <b>{profit}</b> ({margin})", "en": "Profit: <b>{profit}</b> ({margin})"},
    "card.demand": {"ru": " · {label}", "en": " · {label}"},
    "card.footer": {"ru": "<i>{market}, цены {age}</i>", "en": "<i>{market}, prices from {age}</i>"},
    "skill.orange": {"ru": "точно даст навык", "en": "always gives a skill point"},
    "skill.yellow": {"ru": "обычно даёт навык", "en": "usually gives a skill point"},
    "skill.green": {"ru": "навык даёт редко", "en": "rarely gives a skill point"},
    "skill.grey": {"ru": "навык не даёт", "en": "gives no skill"},
    "learn.trainer": {"ru": "у учителя профессии", "en": "from the profession trainer"},
    "learn.vendor": {"ru": "рецепт продаёт торговец", "en": "recipe sold by a vendor"},
    "learn.drop": {"ru": "рецепт выпадает с монстров", "en": "recipe drops from monsters"},
    "learn.quest": {"ru": "за задание", "en": "quest reward"},
    "learn.recipe": {"ru": "из рецепта", "en": "from a recipe"},
    "learn.unknown": {"ru": "неизвестно", "en": "unknown"},
    "gather.title": {"ru": "<b>{name}</b> (добывается: {prof})", "en": "<b>{name}</b> (gathered with {prof})"},
    "gather.ah": {"ru": "Цена на аукционе: {price}, после комиссии {net} за шт.",
                  "en": "AH price: {price}, after cut {net} each"},
    "gather.best": {"ru": "Лучшее применение в твоих рецептах: {recipe}, {value} за {name}",
                    "en": "Best use in your crafts: {recipe}, worth {value} per {name}"},
    "gather.more": {"ru": "Продажа сырьём даёт на {diff} больше за штуку.",
                    "en": "Selling raw earns {diff} more per unit."},
    "gather.none": {"ru": "Ни один твой рецепт не делает из этого что-то дороже.",
                    "en": "None of your recipes turn it into something worth more."},
    "gather.demand": {"ru": "Спрос: {label}", "en": "Demand: {label}"},
    "line.raw": {"ru": "{n}. <b>{name}</b>: сырьём {net} за шт. ({vs})", "en": "{n}. <b>{name}</b>: sell raw {net} each ({vs})"},
    "line.vs": {"ru": "в крафте {value}", "en": "vs {value} crafted"},
    "line.no_better": {"ru": "крафт не выгоднее", "en": "no better craft"},
    "pop.fast": {"ru": "🔥 продаётся быстро", "en": "🔥 sells fast"},
    "pop.steady": {"ru": "👍 продаётся стабильно", "en": "👍 sells steadily"},
    "pop.slow": {"ru": "🐢 продаётся медленно", "en": "🐢 sells slowly"},
    "pop.rare": {"ru": "⚠️ продаётся редко", "en": "⚠️ rarely sells"},
    "age.never": {"ru": "никогда", "en": "never"},
    "age.min": {"ru": "{n} мин назад", "en": "{n} min ago"},
    "age.h": {"ru": "{n} ч назад", "en": "{n} h ago"},
    "age.d": {"ru": "{n} дн. назад", "en": "{n} days ago"},
    "method.ah": {"ru": "аукцион", "en": "AH"},
    "method.vendor": {"ru": "торговец", "en": "vendor"},
    "method.craft": {"ru": "крафт", "en": "craft it"},
    "method.gather": {"ru": "сбор", "en": "gather"},
    "method.none": {"ru": "нет цены", "en": "no price"},
    "method.gather_free": {"ru": "добываешь сам ({prof})", "en": "you gather it ({prof})"},
    "method.gather_ah": {"ru": "добываешь сам, по цене аукциона", "en": "gathered, valued at AH price"},
    "color.orange": {"ru": "оранжевый", "en": "orange"},
    "color.yellow": {"ru": "жёлтый", "en": "yellow"},
    "color.green": {"ru": "зелёный", "en": "green"},
    "color.grey": {"ru": "серый", "en": "grey"},
    "source.trainer": {"ru": "учитель", "en": "trainer"},
    "source.vendor": {"ru": "торговец", "en": "vendor"},
    "source.drop": {"ru": "добыча", "en": "drop"},
    "source.quest": {"ru": "задание", "en": "quest"},
    "source.recipe": {"ru": "рецепт", "en": "recipe"},
}


def t(lang: str, key: str, **values) -> str:
    entry = TEXT[key]
    text = entry.get(lang) or entry[DEFAULT_LANG]
    return text.format(**values) if values else text


def norm(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


def market_label(market: dict | None, lang: str) -> str:
    """'EU PvP · Альянс' for API houses, the stored name for manual imports."""
    if not market:
        return t(lang, "no_market")
    if market.get("ruleset") and market.get("faction"):
        return (f"{market['region'].upper()} {t(lang, 'ruleset.' + market['ruleset'])} · "
                f"{t(lang, 'faction.' + market['faction']).split(' (')[0]}")
    return market["name"]


def prof_name(prof: dict, lang: str) -> str:
    if lang == "ru":
        return PROFESSIONS_RU.get(prof["id"], prof["name"])
    return prof["name"]
