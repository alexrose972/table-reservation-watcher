import logging
from datetime import date, datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)
_scheduler = BackgroundScheduler(timezone="America/New_York")


def run_checks():
    from database import SessionLocal
    from models import Watch
    from checker import check_availability
    from notifier import send_notification

    logger.info("Running daily availability checks...")
    db = SessionLocal()
    try:
        today = date.today().isoformat()
        watches = db.query(Watch).filter(Watch.status == "active").all()
        logger.info(f"Checking {len(watches)} active watch(es)")

        for watch in watches:
            upcoming = [d for d in watch.dates if d["date"] >= today]
            if not upcoming:
                watch.status = "expired"
                continue

            found = check_availability(watch)
            watch.last_checked = datetime.utcnow()

            if found:
                logger.info(f"Slots found for {watch.restaurant_name}: {found}")
                watch.status = "found"
                watch.found_slots = found
                send_notification(watch.email, watch.restaurant_name, watch.url, found)

        db.commit()
        logger.info("Daily check complete")
    except Exception as e:
        logger.error(f"Scheduler error: {e}")
        db.rollback()
    finally:
        db.close()


def start_scheduler():
    _scheduler.add_job(
        run_checks,
        CronTrigger(hour=9, minute=0),
        id="daily_check",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    _scheduler.start()
    logger.info("Scheduler started — daily check at 9:00 AM ET")
