"""
Generic RSS scraper. All sources defined here -- add new ones to SOURCES.
"""
import feedparser
from email.utils import parsedate_to_datetime
from agent.scrapers.base import RawItem

# (name, url)
SOURCES = [
    # General AI / tech (mixed signal -- kept for serendipity)
    ("TechCrunch AI",       "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("VentureBeat AI",      "https://venturebeat.com/ai/feed/"),
    ("The Verge AI",        "https://www.theverge.com/ai-artificial-intelligence/rss/index.xml"),

    # Audio / music tech (high signal)
    ("Music Ally",          "https://musically.com/feed/"),
    ("Podnews",             "https://podnews.net/rss"),
    ("Rain News",           "https://rainnews.com/feed/"),

    # Voice / ad tech / vertical-specific (high signal)
    ("AdExchanger",         "https://www.adexchanger.com/feed/"),
    ("Voicebot.ai",         "https://voicebot.ai/feed/"),

    # Tracked-vendor tag feeds (backup signal -- catches anything our HTML scrapers miss)
    ("TechCrunch ElevenLabs", "https://techcrunch.com/tag/elevenlabs/feed/"),
    ("TechCrunch Suno",       "https://techcrunch.com/tag/suno/feed/"),
    ("TechCrunch AI music",   "https://techcrunch.com/tag/ai-music/feed/"),

    # Vendor blogs -- none of the priority vendors (ElevenLabs, AudioStack, Descript,
    # Resemble AI, AssemblyAI) expose RSS feeds. Their news surfaces via TechCrunch,
    # VentureBeat, and Music Ally. Add dedicated HTML scrapers here if deeper coverage
    # is needed for specific vendors.
]

SOURCE = "RSS"  # overridden per-source in output


def scrape(limit: int = 30) -> list[RawItem]:
    items = []
    for source_name, url in SOURCES:
        try:
            feed = feedparser.parse(url)
        except Exception:
            continue

        for entry in feed.entries[:limit]:
            pub_date = None
            if hasattr(entry, "published"):
                try:
                    pub_date = parsedate_to_datetime(entry.published).date()
                except Exception:
                    pass

            content = ""
            if hasattr(entry, "summary"):
                content = entry.summary
            elif hasattr(entry, "content") and entry.content:
                content = entry.content[0].value

            items.append(RawItem(
                url=entry.link,
                title=entry.title,
                content=content,
                source=source_name,
                date_published=pub_date,
            ))
    return items
