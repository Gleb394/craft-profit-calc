# craft-profit-calc

A Telegram bot that finds profitable crafts on the WoW Forever auction house.
You pick your professions and skill levels (0–300) from buttons, and the bot
lists what is worth crafting right now. Items that actually sell come first,
then the biggest profit.

- **Reagent cost** is the cheapest of the AH price, a vendor, crafting the reagent
  yourself, or gathering it (free, or valued at the AH price; you choose).
- **Sale price** is the AH price times the average quantity made, minus the AH cut
  (5% at the Alliance and Horde houses, 15% at the neutral Blackwater house).
- **Popularity** is estimated from 7 days of scans (items bought per day plus how
  often the item is listed). Slow sellers are flagged ⚠️.
- **Filters:** All, Craft & sell, Skill-ups (orange and yellow recipes), and
  Gather & sell (raw mats worth more on the AH than in any of your crafts).
- **Alerts:** a message after each price update when new deals beat your minimum
  profit and margin.

**Language:** the bot speaks Russian by default and English on request (⚙️ Settings → 🌐).
Item and recipe names follow the Russian game client: the scraper fetches each
item's `ru_RU` name from the Battle.net API once (Forever's item data first, then
Classic Era's), and `/price`, `/recipe` and CSV imports accept Russian or English
names. Until Blizzard API keys are set, names stay in English. To fetch missing
names by hand, run `docker compose run --rm scraper python -m app.scraper --names`.
`data/names_ru.json` keeps a saved copy of the Russian names, used when the API
can't be reached; refresh it with
`docker compose exec scraper python -m app.scraper --export-names /tmp/n.json` and
`docker compose cp scraper:/tmp/n.json data/names_ru.json`.

It runs as three Docker containers: Postgres, a price scraper and the bot. It
only makes outbound connections, so no ports need to be opened.

## Where prices come from

Prices come from pluggable sources in `app/prices/`. Set `PRICE_SOURCE` in
`.env` to one or more of these:

| Source | What it does |
|---|---|
| `blizzard` | Blizzard's official Battle.net Game Data API. WoW Forever has no realms: houses sit under a *ruleset* in the `dynamic-forever-{us,eu}` namespace (`/data/wow/ruleset/{id}/auctions/{house}` plus `/commodities`). Needs a free API client from [develop.battle.net](https://develop.battle.net/access/clients). Blizzard hasn't documented the Forever endpoints and they have changed during the season, so the parser is tolerant. |
| `csv` | Files dropped into `./import/` on the server, or sent to the bot with `/import` (admins only). Columns: `item,price,quantity`. The item is an id or English name, and the price is per unit, like `1g 20s` or `12500` (copper). Auctionator's `Auctionator.lua` SavedVariables file is also accepted, on a best-effort basis. |

Each auction house is a *market*, such as `eu-110`. WoW Forever has no realms:
one house is shared by everyone on the same region, ruleset and faction. Each user
picks their ruleset (PvP by default) and faction under ⚙️ Settings, and the deals
screen has an Alliance / Horde / Neutral switch. To list the houses the API reports, run:

```bash
docker compose run --rm scraper python -m app.scraper --houses
```

The API only names houses "Alliance", "Horde" or "Blackwater". The rulesets come
from players (Alliance 110 PvP, 111 Normal, 112 Hardcore, 119 RP, 123 RP-PvP) and
the order the API lists them in: 110–112 Alliance, 113–115 Horde, 116–118
Blackwater for PvP, Normal and Hardcore, then 119–121 (RP) and 123–125 (RP-PvP).
The table is `HOUSES` in `app/prices/blizzard.py`.

Blizzard's API terms ask you not to keep its data longer than 30 days. Older
scans are deleted automatically (`KEEP_DAYS`).

To add another source (a website, another addon export), write a class with
`name` and `fetch() -> list[MarketData]` and register it in
`app/prices/__init__.py`.

## Recipe data

`data/recipes/<profession>.json` holds one seed file per profession: Alchemy,
Blacksmithing, Enchanting, Engineering, Leatherworking, Tailoring, Mining
(smelting), Herbalism and Skinning (gathering only, so no recipes), Cooking and
First Aid. There are 1,098 recipes in all, plus 55 herb, ore and leather sources
in `data/gather_nodes.json`. The seeds are loaded into Postgres every time the
app starts, so editing a file and restarting is all it takes.

The seeds are built from the game client's own tables (DB2, downloaded from
wago.tools): WoW Forever's (`wowf`, in `data/db2/`) first, then Classic Era's
(`data/db2_classic/`) for the spells the Forever tables don't include. This gives
exact reagent lists and quantities, and real skill colours (yellow, green and grey
points). To refresh them after a game patch, run this where wago.tools is reachable:

```bash
python tools/fetch_db2.py --product wowf      # writes data/db2/
python tools/build_seed_db2.py --dry-run      # shows what changes
python tools/build_seed_db2.py
```

Keep these limits in mind:

- **Skill needed to learn a recipe** isn't in the client tables. Known Classic values
  are kept. For recipes new in Forever, it is estimated as 20 below the yellow
  point and marked `learn_estimated`.
- **Vendor-sold reagents** (vials, thread, dyes, flux, spices, Rhapsody Malt and so
  on) are a hand-kept list in `tools/build_seed.py`. They get the vendor price even
  when nobody lists them on the AH.
- The older seed builder (`tools/build_seed.py`, from the `wow-classic-items`
  package) left some reagents out. It is kept only for that vendor list and the
  gathering table.

## Bot commands

`/start` opens the menu. The other commands are:

- `/deals`: your deals
- `/setprof alchemy 88`: set a skill
- `/price Peacebloom`: the AH price, demand and vendor prices for an item
- `/recipe Major Healing Potion`: one recipe in detail
- `/status`: when each market was last scanned
- `/import`: send a price file (only for ids in `ADMIN_IDS`)

## Deploy on the home server (insideService)

The server runs Linux Mint 20.2, which already has Docker and git. Run these
commands from your own computer over SSH.

```bash
ssh inside@192.168.1.19
```

**1. Make sure the compose plugin is there** (`docker compose version`). If it isn't:

```bash
sudo apt-get update && sudo apt-get install -y docker-compose-plugin
# If apt can't find it (Docker came from Ubuntu's docker.io package), install the plugin by hand:
mkdir -p ~/.docker/cli-plugins
curl -fSL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
  -o ~/.docker/cli-plugins/docker-compose
chmod +x ~/.docker/cli-plugins/docker-compose
docker compose version
sudo usermod -aG docker $USER   # then log out and back in, so sudo isn't needed for docker
```

**2. Get the code** over SSH. The server needs an SSH key added to your GitHub account, so check that first with `ssh -T git@github.com`:

```bash
git clone git@github.com:Gleb394/craft-profit-calc.git
cd craft-profit-calc
```

**3. Fill in `.env`** (it is in `.gitignore`, so it never gets committed):

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

- `TELEGRAM_BOT_TOKEN`: from [@BotFather](https://t.me/BotFather) (`/newbot`).
- `ADMIN_IDS`: your Telegram user id, from [@userinfobot](https://t.me/userinfobot).
- `POSTGRES_PASSWORD`: any long random string, for example from `openssl rand -hex 24`.
- `BLIZZARD_CLIENT_ID` / `BLIZZARD_CLIENT_SECRET`: create a client at
  [develop.battle.net](https://develop.battle.net/access/clients) (any name;
  the redirect URL doesn't matter). Without them, set `PRICE_SOURCE=csv` and
  import prices by hand.
- `FOREVER_REGION`: `eu` or `us`.
- `DEFAULT_MARKET`: optional, for example `eu-111`.

**4. Start it:**

```bash
mkdir -p import
docker compose up -d --build
docker compose logs -f scraper    # first scan; Ctrl+C to stop watching
docker compose ps                 # db, scraper and bot should all be "Up"
```

Then open your bot in Telegram and send `/start`.

All three services use `restart: unless-stopped`, so they come back after a
reboot as long as Docker starts on boot (`sudo systemctl enable docker`).

### Updating

```bash
cd ~/craft-profit-calc
git pull
docker compose up -d --build
```

### Useful commands

```bash
docker compose logs --tail 100 bot                          # bot errors
docker compose run --rm scraper python -m app.scraper --once  # scan now
docker compose exec db psql -U craft craft                   # look at the data
docker compose exec db pg_dump -U craft craft | gzip > backup.sql.gz  # backup
```

If you'd rather use host cron than the built-in schedule, change the scraper's
command to `sleep infinity` and add this to `crontab -e`:

```
*/45 * * * * cd ~/craft-profit-calc && docker compose run --rm scraper python -m app.scraper --once
```

### Server housekeeping

These are from `docs/server.md` in the project:

- Reserve the server's IP on the router (DHCP reservation), because it has
  changed before.
- Use SSH keys, then set `PasswordAuthentication no`.
- Mint 20.2 is end of life. The bot doesn't depend on the host OS, but plan an
  upgrade.
- Memory: the scraper checks every `CHECK_EVERY_MINUTES` (10) whether Blizzard
  has a new snapshot. Unchanged houses answer "not modified" and cost almost
  nothing. Changed houses are downloaded one at a time, the houses users picked
  first, and only items that recipes use are kept. The containers are capped at
  512 MB (scraper), 384 MB (bot) and 768 MB (Postgres). To scrape fewer houses,
  set `FOREVER_HOUSES`.

## Development

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest                                    # unit tests (calculator, parsers, popularity)
TEST_DATABASE_URL=postgresql://user@localhost/craft_test pytest   # plus end-to-end with Postgres
```

The test database is wiped: use a throwaway one.

```
app/
  config.py          settings from .env
  schema.sql         tables (applied on start)
  db.py              queries, seed loading
  prices/            price sources: blizzard.py, csv_import.py
  scraper.py         scheduled price collection
  popularity.py      sales-per-day and presence score
  calc/profit.py     the profit logic
  service.py         caching between db and calculator
  bot/               aiogram 3 bot: handlers, menus, formatting, main
data/                seed files (professions, items, recipes per profession, gather nodes)
tools/               build_seed.py, import_foreverdb.py
tests/
```

## Credits

Recipe seed data is from [wow-classic-items](https://www.npmjs.com/package/wow-classic-items)
(MIT, Nakroma). Auction data comes from Blizzard's Battle.net API, and WoW and
Battle.net are Blizzard trademarks. This project isn't affiliated with Blizzard.
