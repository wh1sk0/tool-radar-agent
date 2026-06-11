"""
APScheduler configuration.
Pipeline runs daily at 7am ET.
Digest posts to Slack every Monday at 9am ET.
"""
import logging
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def start() -> None:
    from agent.pipeline import run as run_pipeline
    from agent.digest import send as send_slack_digest
    from agent.email_digest import send as send_email_digest
    from agent.config import SLACK_WEBHOOK_URL, EMAIL_FROM

    scheduler = BlockingScheduler(timezone="America/New_York")

    scheduler.add_job(
        run_pipeline,
        CronTrigger(hour=7, minute=0),
        id="pipeline",
        name="Daily scrape and enrich",
    )

    # Send whichever digest is configured -- email takes precedence until Slack is set up
    if EMAIL_FROM:
        scheduler.add_job(
            send_email_digest,
            CronTrigger(day_of_week="mon", hour=9, minute=0),
            id="digest",
            name="Weekly email digest",
        )
        logger.info("Digest: email (Mondays 9am ET)")
    elif SLACK_WEBHOOK_URL:
        scheduler.add_job(
            send_slack_digest,
            CronTrigger(day_of_week="mon", hour=9, minute=0),
            id="digest",
            name="Weekly Slack digest",
        )
        logger.info("Digest: Slack (Mondays 9am ET)")
    else:
        logger.warning("No digest configured -- set EMAIL_FROM or SLACK_WEBHOOK_URL in .env")

    logger.info("Scheduler started. Pipeline: daily 7am ET")
    scheduler.start()
