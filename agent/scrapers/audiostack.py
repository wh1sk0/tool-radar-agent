"""
AudioStack blog scraper.

Uses the AudioStack sitemap to discover new blog posts, then fetches each
to extract title and content. English posts only.
"""
import httpx
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from datetime import date
from agent.scrapers.base import RawItem

SOURCE = "AudioStack Blog"
SITEMAP_URL = "https://audiostack.ai/sitemap.xml"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ToolRadarBot/1.0)",
    "Accept": "text/html,application/xhtml+xml",
}


def _get_blog_urls() -> list[str]:
    resp = httpx.get(SITEMAP_URL, headers=HEADERS, timeout=15, follow_redirects=True)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    for loc in root.findall(".//sm:loc", ns):
        url = loc.text.strip()
        # English blog posts only; skip the index page itself
        if "/en/blog/" in url:
            urls.append(url)
    return urls


def _fetch_post(url: str) -> RawItem | None:
    try:
        resp = httpx.get(url, headers=HEADERS, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except Exception:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # Title: og:title > h1 > page title
    title = ""
    og = soup.find("meta", property="og:title")
    if og:
        title = og.get("content", "").strip()
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)
    if not title:
        title = soup.title.string.strip() if soup.title else url

    # Skip soft 404 pages
    if "404" in title or "not found" in title.lower() or "page could not" in title.lower():
        return None

    # Date: look for a <time> tag with datetime attribute
    pub_date: date | None = None
    time_tag = soup.find("time")
    if time_tag:
        dt_str = time_tag.get("datetime", "")
        if dt_str:
            try:
                pub_date = date.fromisoformat(dt_str[:10])
            except ValueError:
                pass

    # Content: article > main > body, capped at 3000 chars
    content_el = soup.find("article") or soup.find("main") or soup.body
    content = content_el.get_text(separator=" ", strip=True)[:3000] if content_el else ""

    return RawItem(url=url, title=title, content=content, source=SOURCE, date_published=pub_date)


def scrape(limit: int = 10) -> list[RawItem]:
    """Return up to `limit` recent AudioStack blog posts."""
    try:
        urls = _get_blog_urls()
    except Exception:
        return []

    items = []
    for url in urls[:limit]:
        item = _fetch_post(url)
        if item:
            items.append(item)
    return items
