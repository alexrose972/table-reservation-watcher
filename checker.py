import re
import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, date as date_type

logger = logging.getLogger(__name__)

RESY_API_KEY = "VbWk7s3L4KiK5fzlO7JD3Q5EYolJI7n5"
RESY_HEADERS = {
    "Authorization": f'ResyAPI api_key="{RESY_API_KEY}"',
    "X-Origin": "https://resy.com",
    "Referer": "https://resy.com/",
    "Origin": "https://resy.com",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


# ─── Platform detection ───────────────────────────────────────────────────────

def detect_platform(url: str) -> str | None:
    if "resy.com" in url:
        return "resy"
    if "opentable.com" in url:
        return "opentable"
    return None


def get_venue_info(url: str) -> tuple[str | None, str | None, str | None]:
    """Return (venue_id, image_url, platform)."""
    platform = detect_platform(url)
    if platform == "resy":
        city, slug = _parse_resy_url(url)
        if city and slug:
            venue_id, image_url = _get_resy_venue(city, slug)
            return venue_id, image_url, "resy"
    elif platform == "opentable":
        rid, image_url = _get_opentable_venue(url)
        return rid, image_url, "opentable"
    return None, None, platform


# ─── Resy ────────────────────────────────────────────────────────────────────

def _parse_resy_url(url: str) -> tuple[str | None, str | None]:
    m = re.match(r"https?://resy\.com/cities/([^/?#]+)/(?:venues/)?([^/?#]+)", url)
    if m:
        return m.group(1), m.group(2)
    return None, None


def _get_resy_venue(city: str, slug: str) -> tuple[str | None, str | None]:
    try:
        resp = requests.get(
            "https://api.resy.com/3/venue",
            headers=RESY_HEADERS,
            params={"url_slug": slug, "location": city},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        venue_id = str(data["id"]["resy"])
        images = data.get("images", [])
        return venue_id, images[0] if images else None
    except Exception as e:
        logger.error(f"Resy venue lookup failed ({city}/{slug}): {e}")
        return None, None


def _check_resy(venue_id: str, date: str, time_start: str, time_end: str, party_size: int) -> list[str]:
    try:
        resp = requests.get(
            "https://api.resy.com/4/find",
            headers=RESY_HEADERS,
            params={"lat": 0, "long": 0, "day": date, "party_size": party_size, "venue_id": venue_id},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        slots = []
        for venue in data.get("results", {}).get("venues", []):
            for slot in venue.get("slots", []):
                start_str = slot.get("date", {}).get("start", "")
                if not start_str:
                    continue
                # "2024-01-15 18:30:00" → "18:30"
                t = start_str.split(" ")[1][:5] if " " in start_str else ""
                if t and time_start <= t <= time_end:
                    seat_type = slot.get("config", {}).get("type", "")
                    slots.append(f"{t} ({seat_type})" if seat_type else t)
        return slots
    except Exception as e:
        logger.error(f"Resy availability check failed (venue {venue_id}): {e}")
        return []


# ─── OpenTable ───────────────────────────────────────────────────────────────

def _get_opentable_venue(url: str) -> tuple[str | None, str | None]:
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=15, allow_redirects=True)
        soup = BeautifulSoup(resp.text, "html.parser")

        og = soup.find("meta", property="og:image")
        image_url = og.get("content") if og else None

        rid = None
        for pattern in [
            r'"rid"\s*:\s*(\d+)',
            r'"restaurantId"\s*:\s*(\d+)',
            r'"restaurant_id"\s*:\s*(\d+)',
            r'data-rid="(\d+)"',
            r'[?&]rid=(\d+)',
        ]:
            m = re.search(pattern, resp.text)
            if m:
                rid = m.group(1)
                break

        if not rid:
            m = re.search(r"/(\d{5,7})(?:[/?#]|$)", resp.url)
            if m:
                rid = m.group(1)

        return rid, image_url
    except Exception as e:
        logger.error(f"OpenTable venue lookup failed ({url}): {e}")
        return None, None


def _check_opentable(rid: str, date: str, time_start: str, time_end: str, party_size: int) -> list[str]:
    try:
        start_dt = datetime.strptime(f"{date} {time_start}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{date} {time_end}", "%Y-%m-%d %H:%M")

        resp = requests.get(
            "https://www.opentable.com/dapi/consumer/availability/search",
            params={
                "restaurantId": rid,
                "partySize": party_size,
                "startDateTime": start_dt.strftime("%Y-%m-%dT%H:%M:00"),
                "endDateTime": end_dt.strftime("%Y-%m-%dT%H:%M:00"),
            },
            headers={**BROWSER_HEADERS, "Accept": "application/json", "Referer": "https://www.opentable.com/"},
            timeout=15,
        )
        if resp.status_code != 200:
            return []

        data = resp.json()
        slots = []
        for t in data.get("availability", data.get("times", [])):
            raw = t.get("dateTime", t.get("time", ""))
            m = re.search(r"T?(\d{2}:\d{2})", raw)
            if m and time_start <= m.group(1) <= time_end:
                slots.append(m.group(1))
        return list(set(slots))
    except Exception as e:
        logger.error(f"OpenTable availability check failed (rid {rid}): {e}")
        return []


# ─── Unified checker ─────────────────────────────────────────────────────────

def check_availability(watch) -> dict[str, list[str]]:
    """Check all future dates for a watch. Returns {date: [slots]}."""
    today = date_type.today().isoformat()
    found: dict[str, list[str]] = {}

    for entry in watch.dates:
        d = entry["date"]
        if d < today:
            continue
        if watch.url_type == "resy" and watch.venue_id:
            slots = _check_resy(watch.venue_id, d, entry["time_start"], entry["time_end"], watch.party_size)
        elif watch.url_type == "opentable" and watch.venue_id:
            slots = _check_opentable(watch.venue_id, d, entry["time_start"], entry["time_end"], watch.party_size)
        else:
            slots = []

        if slots:
            found[d] = slots

    return found
