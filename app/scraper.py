"""Price collector. Checks for new prices every CHECK_EVERY_MINUTES (default 10).

Blizzard publishes a new auction snapshot about once an hour. Each check asks
every house "changed since last time?" (If-Modified-Since); unchanged houses
answer 304 with no body, so frequent checks are cheap. Changed houses are
downloaded one at a time, filtered to the items the recipes use, stored, and
freed before the next one, which keeps the container well under 512 MB.

    python -m app.scraper            run forever on a schedule
    python -m app.scraper --once     one scan, then exit (for host cron)
    python -m app.scraper --houses   list the Forever auction houses the API reports
"""
from __future__ import annotations

import argparse
import gc
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler

from app import db, popularity
from app.config import settings
from app.prices import MarketData, build_sources

log = logging.getLogger("scraper")


def store(data: MarketData) -> int:
    db.upsert_market(data.market_id, data.region, data.house_id, data.name, data.ah_cut,
                     data.ruleset, data.faction)
    scrape_id = db.save_scrape(data.market_id, data.source, data.prices, data.taken_at)
    db.save_popularity(data.market_id, popularity.from_totals(*db.popularity_totals(data.market_id, days=7)))
    log.info("market %s: %d items stored (scrape %d)", data.market_id, len(data.prices), scrape_id)
    return scrape_id


_sources = None   # kept between runs so "changed since?" checks remember the last download


def sources():
    global _sources
    if _sources is None:
        _sources = build_sources(settings.price_sources)
    return _sources


def fill_russian_names() -> None:
    """Fetch Russian item names (ru_RU) once for items that don't have one yet."""
    if "blizzard" not in settings.price_sources or not settings.blizzard_client_id:
        return
    missing = db.items_missing_ru()
    if not missing:
        return
    from app.prices.blizzard import BlizzardForeverSource
    log.info("fetching Russian names for %d items", len(missing))
    try:
        names = BlizzardForeverSource().item_names(missing, "ru_RU")
    except Exception:
        log.exception("fetching Russian item names failed")
        return
    db.set_names_ru(names)
    log.info("stored %d Russian item names (%d not found)", len(names), len(missing) - len(names))


def run_once() -> None:
    started = datetime.now(timezone.utc)
    stored = 0
    keep = db.catalog_item_ids()
    first = db.users_markets(settings.default_ruleset, settings.default_faction, settings.region)
    for source in sources():
        try:
            if hasattr(source, "iter_markets"):
                source.checked = []
                for data in source.iter_markets(keep_items=keep, first=first):
                    if data.prices:          # an empty house (e.g. Hardcore not open) adds nothing
                        store(data)
                        stored += 1
                    del data
                db.mark_checked(source.checked)
            else:
                for data in source.fetch():
                    store(data)
                    stored += 1
        except Exception:  # one broken source must not stop the others
            log.exception("price source %s failed", source.name)
        gc.collect()
    removed = db.prune(settings.keep_days)
    if removed:
        log.info("pruned %d scans older than %d days", removed, settings.keep_days)
    log.info("check finished in %.0fs: %d new snapshots",
             (datetime.now(timezone.utc) - started).total_seconds(), stored)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # one line per request is too noisy
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--houses", action="store_true")
    parser.add_argument("--names", action="store_true", help="only fetch missing Russian item names")
    parser.add_argument("--export-names", metavar="FILE",
                        help="write the Russian item names in the database to FILE (data/names_ru.json)")
    args = parser.parse_args()

    if args.houses:
        from app.prices.blizzard import BlizzardForeverSource
        src = BlizzardForeverSource()
        for hid, name in src.houses():
            print(f"{settings.region}-{hid}\t{src.label(hid, name)}\tcut {src.cut_for(name):.0%}")
        return

    db.prepare()
    dropped = db.drop_untracked_prices()
    if dropped:
        log.info("dropped %d stored prices of items no recipe uses", dropped)
    if args.export_names:
        import json
        from pathlib import Path
        names = db.names_ru()
        Path(args.export_names).write_text(
            json.dumps({str(k): v for k, v in names.items()}, ensure_ascii=False, indent=0) + "\n")
        print(f"wrote {len(names)} names to {args.export_names}")
        return
    if args.names:
        fill_russian_names()
        return
    settings.import_dir.mkdir(parents=True, exist_ok=True)
    fill_russian_names()   # names first, so the bot never shows English while the first check runs
    run_once()
    if args.once:
        return
    sched = BlockingScheduler(timezone="UTC")
    sched.add_job(run_once, "interval", minutes=settings.check_every_minutes,
                  max_instances=1, coalesce=True, misfire_grace_time=300)
    log.info("checking for new prices every %d minutes", settings.check_every_minutes)
    sched.start()


if __name__ == "__main__":
    main()
