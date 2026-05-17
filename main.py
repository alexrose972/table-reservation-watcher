import logging
import uuid
import os
from datetime import date, datetime
from typing import List

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from database import engine, get_db
from models import Base, Watch
from checker import get_venue_info
from scheduler import start_scheduler

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Table — Reservation Monitor")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

start_scheduler()
app.mount("/static", StaticFiles(directory="static"), name="static")


# ─── Schemas ─────────────────────────────────────────────────────────────────

class DateEntry(BaseModel):
    date: str        # YYYY-MM-DD
    time_start: str  # HH:MM
    time_end: str    # HH:MM


class WatchCreate(BaseModel):
    email: str
    restaurant_name: str
    url: str
    party_size: int
    dates: List[DateEntry]


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.get("/style.css")
async def css():
    return FileResponse("static/style.css", media_type="text/css")


@app.get("/app.js")
async def js():
    return FileResponse("static/app.js", media_type="application/javascript")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/watches")
async def create_watch(payload: WatchCreate, background_tasks: BackgroundTasks):
    if not (1 <= len(payload.dates) <= 3):
        raise HTTPException(400, "Provide between 1 and 3 dates")
    if not (1 <= payload.party_size <= 20):
        raise HTTPException(400, "Party size must be between 1 and 20")

    watch_id = str(uuid.uuid4())
    db = next(get_db())

    db_watch = Watch(
        id=watch_id,
        email=payload.email,
        restaurant_name=payload.restaurant_name,
        url=payload.url,
        party_size=payload.party_size,
        dates=[d.model_dump() for d in payload.dates],
        status="pending",
        created_at=datetime.utcnow(),
    )
    db.add(db_watch)
    db.commit()

    background_tasks.add_task(_fetch_venue_info, watch_id, payload.url)
    return {"id": watch_id, "status": "pending"}


@app.get("/api/watches")
async def list_watches(email: str):
    db = next(get_db())
    today = date.today().isoformat()
    watches = db.query(Watch).filter(Watch.email == email).order_by(Watch.created_at.desc()).all()

    changed = False
    for w in watches:
        if w.status == "active" and all(d["date"] < today for d in w.dates):
            w.status = "expired"
            changed = True
    if changed:
        db.commit()

    return [w.to_dict() for w in watches]


@app.get("/api/watches/all")
async def list_all_watches():
    """Public feed — shows all active watches (no email filtering)."""
    db = next(get_db())
    today = date.today().isoformat()
    watches = db.query(Watch).order_by(Watch.created_at.desc()).limit(200).all()

    changed = False
    for w in watches:
        if w.status == "active" and all(d["date"] < today for d in w.dates):
            w.status = "expired"
            changed = True
    if changed:
        db.commit()

    return [w.to_dict() for w in watches]


@app.delete("/api/watches/{watch_id}")
async def delete_watch(watch_id: str, email: str):
    db = next(get_db())
    watch = db.query(Watch).filter(Watch.id == watch_id, Watch.email == email).first()
    if not watch:
        raise HTTPException(404, "Watch not found")
    db.delete(watch)
    db.commit()
    return {"deleted": True}


@app.post("/api/watches/{watch_id}/check")
async def manual_check(watch_id: str, background_tasks: BackgroundTasks):
    """Trigger an immediate availability check for one watch."""
    db = next(get_db())
    watch = db.query(Watch).filter(Watch.id == watch_id).first()
    if not watch:
        raise HTTPException(404, "Watch not found")
    background_tasks.add_task(_run_single_check, watch_id)
    return {"status": "checking"}


# ─── Background tasks ─────────────────────────────────────────────────────────

def _fetch_venue_info(watch_id: str, url: str):
    db = next(get_db())
    try:
        venue_id, image_url, url_type = get_venue_info(url)
        watch = db.query(Watch).filter(Watch.id == watch_id).first()
        if watch:
            watch.venue_id = venue_id
            watch.image_url = image_url
            watch.url_type = url_type
            watch.status = "active" if venue_id else "error"
            db.commit()
            logger.info(f"Venue info fetched for {watch_id}: id={venue_id} type={url_type}")
    except Exception as e:
        logger.error(f"Venue fetch failed for {watch_id}: {e}")
        db.rollback()
    finally:
        db.close()


def _run_single_check(watch_id: str):
    from checker import check_availability
    from notifier import send_notification

    db = next(get_db())
    try:
        watch = db.query(Watch).filter(Watch.id == watch_id).first()
        if not watch or watch.status not in ("active", "pending"):
            return
        found = check_availability(watch)
        watch.last_checked = datetime.utcnow()
        if found:
            watch.status = "found"
            watch.found_slots = found
            send_notification(watch.email, watch.restaurant_name, watch.url, found)
        db.commit()
    except Exception as e:
        logger.error(f"Manual check failed for {watch_id}: {e}")
        db.rollback()
    finally:
        db.close()
