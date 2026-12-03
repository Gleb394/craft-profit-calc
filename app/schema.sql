-- Applied on every start; every statement is idempotent.

CREATE TABLE IF NOT EXISTS profession (
    id   text PRIMARY KEY,               -- slug, e.g. alchemy
    name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('crafting', 'gathering', 'secondary'))
);

CREATE TABLE IF NOT EXISTS item (
    id                int PRIMARY KEY,
    name              text NOT NULL,
    vendor_buy_price  int,                -- copper, NULL if no vendor sells it
    vendor_sell_price int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS item_name_lower ON item (lower(name));
-- Russian name from the Battle.net API (filled in by the scraper)
ALTER TABLE item ADD COLUMN IF NOT EXISTS name_ru text;

CREATE TABLE IF NOT EXISTS recipe (
    id               text PRIMARY KEY,   -- <profession>-<product item id>
    profession_id    text NOT NULL REFERENCES profession(id),
    name             text NOT NULL,
    product_item_id  int NOT NULL REFERENCES item(id),
    product_qty_min  numeric NOT NULL DEFAULT 1,
    product_qty_max  numeric NOT NULL DEFAULT 1,
    learn_skill      int NOT NULL,
    yellow_at        int NOT NULL,
    green_at         int NOT NULL,
    grey_at          int NOT NULL,
    colors_estimated boolean NOT NULL DEFAULT true,
    source           text NOT NULL DEFAULT 'trainer'
);

CREATE TABLE IF NOT EXISTS recipe_reagent (
    recipe_id text NOT NULL REFERENCES recipe(id) ON DELETE CASCADE,
    item_id   int NOT NULL REFERENCES item(id),
    qty       int NOT NULL,
    PRIMARY KEY (recipe_id, item_id)
);

CREATE TABLE IF NOT EXISTS gather_node (
    item_id        int NOT NULL REFERENCES item(id),
    profession_id  text NOT NULL REFERENCES profession(id),
    skill_required int NOT NULL,
    PRIMARY KEY (item_id, profession_id)
);

-- One auction house. WoW Forever has no realms: a house is region + ruleset + faction.
CREATE TABLE IF NOT EXISTS market (
    id       text PRIMARY KEY,           -- e.g. eu-111, or csv-<name> for imports
    region   text NOT NULL,
    house_id int,
    name     text NOT NULL,
    ah_cut   numeric NOT NULL DEFAULT 0.05
);

ALTER TABLE market ADD COLUMN IF NOT EXISTS ruleset text;   -- pvp | normal | hardcore | rp | rp_pvp
ALTER TABLE market ADD COLUMN IF NOT EXISTS faction text;   -- alliance | horde | neutral
ALTER TABLE market ADD COLUMN IF NOT EXISTS checked_at timestamptz;  -- last time the scraper asked for new data

-- One price scan of one market.
CREATE TABLE IF NOT EXISTS scrape (
    id        serial PRIMARY KEY,
    market_id text NOT NULL REFERENCES market(id),
    taken_at  timestamptz NOT NULL DEFAULT now(),
    source    text NOT NULL,
    items     int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS scrape_market_time ON scrape (market_id, taken_at DESC);

CREATE TABLE IF NOT EXISTS price_snapshot (
    scrape_id     int NOT NULL REFERENCES scrape(id) ON DELETE CASCADE,
    item_id       int NOT NULL,
    min_buyout    bigint NOT NULL,        -- copper per unit
    median_buyout bigint NOT NULL,        -- copper per unit, all listed units
    p25_buyout    bigint NOT NULL,        -- copper per unit, cheapest quarter of units
    quantity      int NOT NULL,
    PRIMARY KEY (scrape_id, item_id)
);
CREATE INDEX IF NOT EXISTS price_snapshot_item ON price_snapshot (item_id);

CREATE TABLE IF NOT EXISTS item_popularity (
    market_id     text NOT NULL REFERENCES market(id),
    item_id       int NOT NULL,
    sales_per_day numeric NOT NULL,
    presence      numeric NOT NULL,
    score         numeric NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (market_id, item_id)
);

CREATE TABLE IF NOT EXISTS user_profile (
    tg_user_id        bigint PRIMARY KEY,
    market_id         text REFERENCES market(id),
    gathered_free     boolean NOT NULL DEFAULT true,
    alerts_on         boolean NOT NULL DEFAULT false,
    alert_min_profit  bigint NOT NULL DEFAULT 50000,   -- copper (5g)
    alert_min_margin  numeric NOT NULL DEFAULT 0.20,
    last_alert_scrape int NOT NULL DEFAULT 0
);
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS lang text NOT NULL DEFAULT 'ru';
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS ruleset text;   -- NULL = DEFAULT_RULESET
ALTER TABLE user_profile ADD COLUMN IF NOT EXISTS faction text;   -- NULL = DEFAULT_FACTION

CREATE TABLE IF NOT EXISTS user_profession (
    tg_user_id    bigint NOT NULL REFERENCES user_profile(tg_user_id) ON DELETE CASCADE,
    profession_id text NOT NULL REFERENCES profession(id),
    skill         int NOT NULL CHECK (skill BETWEEN 0 AND 300),
    PRIMARY KEY (tg_user_id, profession_id)
);
