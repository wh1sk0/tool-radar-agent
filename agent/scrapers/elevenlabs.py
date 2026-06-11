"""
ElevenLabs scraper.

ElevenLabs' blog is fully client-side rendered and not scrapeable without
a headless browser. Instead, we scrape two server-rendered sources:
  1. Their changelog at /changelog (product updates, new features)
  2. Their newsroom / press page at /press (funding, partnerships, launches)

If either changes structure, it fails silently and returns [].
"""
import httpx
import re
from bs4 import BeautifulSoup
from datetime import date
from agent.scrapers.base import RawItem

SOURCE = "ElevenLabs"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

PAGES = [
    # /changelog redirects to /docs/changelog as of 2026-Q2; keep the docs URL
    # so post-redirect link parsing finds /docs/changelog/* sub-paths.
    ("https://elevenlabs.io/docs/changelog", "ElevenLabs Changelog"),
    ("https://elevenlabs.io/press",          "ElevenLabs Press"),
]


def _parse_date(text: str) -> date | None:
    """Best-effort parse of common date strings like 'March 25, 2026' or '2026-03-25'."""
    text = text.strip()
    # ISO format
    m = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            return date.fromisoformat(m.group(1))
        except ValueError:
            pass
    # Month name format
    months = {
        "january": 1, "february": 2, "march": 3, "april": 4,
        "may": 5, "june": 6, "july": 7, "august": 8,
        "september": 9, "october": 10, "november": 11, "december": 12,
    }
    m = re.search(r"(\w+)\s+(\d{1,2}),?\s+(\d{4})", text, re.IGNORECASE)
    if m:
        month = months.get(m.group(1).lower())
        if month:
            try:
                return date(int(m.group(3)), month, int(m.group(2)))
            except ValueError:
                pass
    return None


def _scrape_page(url: str, source_label: str, limit: int) -> list[RawItem]:
    try:
        resp = httpx.get(url, headers=HEADERS, timeout=20, follow_redirects=True)
        resp.raise_for_status()
    except Exception:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")

    # Strategy: find all <a> tags that link to sub-pages under this URL,
    # paired with an adjacent heading or strong text as title.
    base_path = url.replace("https://elevenlabs.io", "")
    items = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"]
        # Only sub-paths (e.g. /changelog/voice-design, /press/elevenlabs-raises...)
        if not href.startswith(base_path + "/"):
            continue
        full_url = f"https://elevenlabs.io{href}" if href.startswith("/") else href
        if full_url in seen:
            continue
        seen.add(full_url)

        # Title: text of the link, or nearest heading sibling
        title = a.get_text(strip=True)
        if not title or len(title) < 10:
            heading = a.find(["h1", "h2", "h3", "h4"])
            if heading:
                title = heading.get_text(strip=True)
        if not title or len(title) < 5:
            continue

        # Date: look for a time tag or date-like text near the link
        pub_date = None
        container = a.parent or a
        time_tag = container.find("time")
        if time_tag:
            dt = time_tag.get("datetime", "") or time_tag.get_text()
            pub_date = _parse_date(dt)
        if not pub_date:
            # scan nearby text for a date pattern
            nearby_text = container.get_text()
            pub_date = _parse_date(nearby_text)

        items.append(RawItem(
            url=full_url,
            title=title,
            content="",
            source=source_label,
            date_published=pub_date,
        ))

        if len(items) >= limit:
            break

    return items


def scrape(limit: int = 10) -> list[RawItem]:
    items = []
    per_page = max(limit // len(PAGES), 5)
    for url, label in PAGES:
        items.extend(_scrape_page(url, label, per_page))
    return items[:limit]
