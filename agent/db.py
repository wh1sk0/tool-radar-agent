from datetime import datetime, timedelta
from supabase import create_client, Client
from agent.config import SUPABASE_URL, SUPABASE_KEY

_client: Client | None = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _client


def url_exists(url: str) -> bool:
    result = get_client().table("vendors").select("id").eq("source_url", url).execute()
    return len(result.data) > 0


def insert_vendor(item: dict) -> None:
    get_client().table("vendors").insert(item).execute()


def get_recent_vendors(days: int = 7, max_age_days: int = 30) -> list[dict]:
    """
    Recent items for the digest.

    `days` = how far back the ingestion window goes (when the agent saw it).
    `max_age_days` = how old the article itself can be (when it was published).
    The published-date guard keeps archive content from leaking into the
    digest when a scraper picks up a blog index that includes older posts.

    Items with a NULL date_published are kept (some scrapers can't reliably
    extract a publish date) -- excluding them silently dropped legitimate
    content.
    """
    ingested_cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
    published_cutoff = (datetime.utcnow() - timedelta(days=max_age_days)).date().isoformat()
    result = (
        get_client()
        .table("vendors")
        .select("*")
        .gte("date_ingested", ingested_cutoff)
        .or_(f"date_published.gte.{published_cutoff},date_published.is.null")
        .order("sr_relevance_score", desc=True)
        .execute()
    )
    return result.data


def get_watchlist() -> list[dict]:
    """
    Watchlist now lives in a Google Sheet so non-technical contributors can
    edit it without SQL. Delegates to agent.sheets to keep the call site
    unchanged for callers like the enrichment layer.
    """
    from agent import sheets
    return sheets.get_watchlist()
