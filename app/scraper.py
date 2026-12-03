"""Price collector. Runs every SCRAPE_EVERY_MINUTES inside its own container.

    python -m app.scraper            run forever on a schedule
    python -m app.scraper --once     one scan, then exit (for host cron)
    python -m app.scraper --houses   list the Forever auction houses the API reports
"""
from __future__ import annotations

import argparse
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
    times, hist = db.snapshot_history(data.market_id, days=7)
    db.save_popularity(data.market_id, popularity.compute(times, hist))
    log.info("market %s: %d items stored (scrape %d)", data.market_id, len(data.prices), scrape_id)
    return scrape_id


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
    for source in build_sources(settings.price_sources):
        try:
            for data in source.fetch():
                store(data)
        except Exception:  # one broken source must not stop the others
            log.exception("price source %s failed", source.name)
    removed = db.prune(settings.keep_days)
    if removed:
        log.info("pruned %d scans older than %d days", removed, settings.keep_days)
    log.info("scan finished in %.0fs", (datetime.now(timezone.utc) - started).total_seconds())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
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
    run_once()
    fill_russian_names()
    if args.once:
        return
    sched = BlockingScheduler(timezone="UTC")
    sched.add_job(run_once, "interval", minutes=settings.scrape_every_minutes,
                  max_instances=1, coalesce=True)
    log.info("scraping every %d minutes", settings.scrape_every_minutes)
    sched.start()


if __name__ == "__main__":
    main()
