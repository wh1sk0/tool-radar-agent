"""
Main pipeline. Loads scrapers, deduplicates, enriches, inserts.
"""
import logging
from agent import db, enrichment, sheets
from agent.scrapers import rss, audiostack, elevenlabs

logger = logging.getLogger(__name__)

# Add scrapers here as they're built. Each module must expose scrape() and SOURCE.
SCRAPERS = [rss, audiostack, elevenlabs]


def run() -> dict:
    logger.info("Pipeline starting")

    watchlist = db.get_watchlist()
    logger.info(f"Loaded {len(watchlist)} active watchlist vendors")

    feedback = sheets.get_recent_feedback(days=30)
    if feedback:
        logger.info(f"Loaded {len(feedback)} feedback signals from the last 30 days")

    raw_items = []
    for scraper in SCRAPERS:
        try:
            items = scraper.scrape()
            logger.info(f"{scraper.SOURCE}: {len(items)} items fetched")
            raw_items.extend(items)
        except Exception as e:
            logger.error(f"Scraper {scraper.__name__} failed: {e}")

    inserted = skipped_existing = skipped_irrelevant = errors = 0

    for item in raw_items:
        if db.url_exists(item.url):
            skipped_existing += 1
            continue

        try:
            enriched = enrichment.enrich(item, watchlist, feedback)
        except Exception as e:
            logger.error(f"Enrichment failed for {item.url}: {e}")
            errors += 1
            continue

        if enriched is None:
            skipped_irrelevant += 1
            continue

        try:
            db.insert_vendor(enriched)
            inserted += 1
            logger.info(
                f"Inserted: [{enriched['sr_relevance_score']}★ | {enriched['recommendation']}] "
                f"{enriched['title'][:80]}"
            )
        except Exception as e:
            logger.error(f"DB insert failed for {item.url}: {e}")
            errors += 1

    summary = {
        "inserted": inserted,
        "skipped_existing": skipped_existing,
        "skipped_irrelevant": skipped_irrelevant,
        "errors": errors,
    }
    logger.info(f"Pipeline complete: {summary}")
    return summary
