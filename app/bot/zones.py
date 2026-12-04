"""Zone names by the game's zone id (AreaTable), as Wowhead's vendor lists give them."""
from __future__ import annotations

ZONES: dict[int, tuple[str, str]] = {
    # Eastern Kingdoms
    1: ("Дун Морог", "Dun Morogh"),
    3: ("Бесплодные земли", "Badlands"),
    4: ("Выжженные земли", "Blasted Lands"),
    8: ("Болото Печали", "Swamp of Sorrows"),
    10: ("Сумеречный лес", "Duskwood"),
    11: ("Болотина", "Wetlands"),
    12: ("Элвиннский лес", "Elwynn Forest"),
    28: ("Западные Чумные земли", "Western Plaguelands"),
    33: ("Тернистая долина", "Stranglethorn Vale"),
    36: ("Альтеракские горы", "Alterac Mountains"),
    38: ("Лох Модан", "Loch Modan"),
    40: ("Западный Край", "Westfall"),
    41: ("Перевал Мертвого Ветра", "Deadwind Pass"),
    44: ("Красногорье", "Redridge Mountains"),
    45: ("Нагорье Арати", "Arathi Highlands"),
    46: ("Пылающие степи", "Burning Steppes"),
    47: ("Внутренние земли", "The Hinterlands"),
    51: ("Тлеющее ущелье", "Searing Gorge"),
    85: ("Тирисфальские леса", "Tirisfal Glades"),
    130: ("Серебряный бор", "Silverpine Forest"),
    139: ("Восточные Чумные земли", "Eastern Plaguelands"),
    267: ("Предгорья Хилсбрада", "Hillsbrad Foothills"),
    1497: ("Подгород", "Undercity"),
    1519: ("Штормград", "Stormwind City"),
    1537: ("Стальгорн", "Ironforge"),
    # Kalimdor
    14: ("Дуротар", "Durotar"),
    15: ("Пылевые топи", "Dustwallow Marsh"),
    16: ("Азшара", "Azshara"),
    17: ("Степи", "The Barrens"),
    141: ("Тельдрассил", "Teldrassil"),
    148: ("Темные берега", "Darkshore"),
    215: ("Мулгор", "Mulgore"),
    331: ("Ясеневый лес", "Ashenvale"),
    357: ("Фералас", "Feralas"),
    361: ("Оскверненный лес", "Felwood"),
    400: ("Тысяча Игл", "Thousand Needles"),
    405: ("Пустоши", "Desolace"),
    406: ("Когтистые горы", "Stonetalon Mountains"),
    440: ("Танарис", "Tanaris"),
    490: ("Кратер Ун'Горо", "Un'Goro Crater"),
    493: ("Лунная поляна", "Moonglade"),
    618: ("Зимние Ключи", "Winterspring"),
    1377: ("Силитус", "Silithus"),
    1637: ("Оргриммар", "Orgrimmar"),
    1638: ("Громовой Утес", "Thunder Bluff"),
    1657: ("Дарнас", "Darnassus"),
    # Instances and other places vendors stand in
    2017: ("Стратхольм", "Stratholme"),
    2557: ("Забытый город", "Dire Maul"),
    2597: ("Альтеракская долина", "Alterac Valley"),
    3277: ("Ущелье Песни Войны", "Warsong Gulch"),
    3358: ("Низина Арати", "Arathi Basin"),
    1584: ("Глубины Черной горы", "Blackrock Depths"),
    1583: ("Пик Черной горы", "Blackrock Spire"),
    3428: ("Ан'Кираж", "Ahn'Qiraj"),
    2100: ("Мародон", "Maraudon"),
}


def zone_name(zone_id: int | None, lang: str) -> str | None:
    if zone_id is None:
        return None
    names = ZONES.get(int(zone_id))
    if not names:
        return None
    return names[0] if lang == "ru" else names[1]
