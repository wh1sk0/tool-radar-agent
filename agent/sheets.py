"""
Google Sheets helpers for the watchlist (and, in a later phase, feedback log).

The Sheet is the editable source of truth for which vendors Tool Radar pays
attention to. Non-technical people can edit rows directly; the service account
is read-only on the Watchlist tab.

Auth model: service account JSON key, path supplied via the
GOOGLE_SERVICE_ACCOUNT_JSON env var. Never commit the key to git.
"""
import logging
from datetime import datetime, timedelta
from functools import lru_cache

import gspread
from google.oauth2.service_account import Credentials

from agent.config import GOOGLE_SERVICE_ACCOUNT_JSON, WATCHLIST_SHEET_ID

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
WATCHLIST_TAB = "Watchlist"
FEEDBACK_TAB = "Feedback_Log"


@lru_cache(maxsize=1)
def _client() -> gspread.Client:
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise RuntimeError(
            "GOOGLE_SERVICE_ACCOUNT_JSON is not set. See README 'Watchlist Sheet' "
            "for setup steps."
        )
    creds = Credentials.from_service_account_file(
        GOOGLE_SERVICE_ACCOUNT_JSON, scopes=SCOPES
    )
    return gspread.authorize(creds)


def get_watchlist() -> list[dict]:
    """
    Read the Watchlist tab and return active rows in the same shape the
    Supabase watchlist table used to return: list of dicts with keys
    vendor_name, category, notes, priority, active.

    Expected Sheet columns (header row): vendor_name, category, notes,
    priority, active. Extra columns are ignored. Missing rows return [].
    """
    if not WATCHLIST_SHEET_ID:
        logger.warning("WATCHLIST_SHEET_ID not set; returning empty watchlist.")
        return []

    sheet = _client().open_by_key(WATCHLIST_SHEET_ID).worksheet(WATCHLIST_TAB)
    rows = sheet.get_all_records()

    out: list[dict] = []
    for row in rows:
        if not str(row.get("vendor_name", "")).strip():
            continue
        active_cell = str(row.get("active", "")).strip().upper()
        if active_cell in ("FALSE", "NO", "0"):
            continue
        priority_raw = row.get("priority", 3)
        try:
            priority = int(priority_raw)
        except (TypeError, ValueError):
            priority = 3
        out.append(
            {
                "vendor_name": str(row["vendor_name"]).strip(),
                "category": str(row.get("category", "")).strip() or None,
                "notes": str(row.get("notes", "")).strip() or None,
                "priority": priority,
                "active": True,
            }
        )
    return out


def get_recent_feedback(days: int = 30) -> list[dict]:
    """
    Read the Feedback_Log tab (populated by the Google Form) and return
    submissions from the last `days` days.

    Expected columns: Timestamp (Forms default), vendor_name, reaction,
    free_text, source_url. Tolerant of column name variations -- pulls by
    case-insensitive substring match.

    Returns [] if the tab doesn't exist yet (form hasn't been wired up) so
    enrichment keeps working.
    """
    if not WATCHLIST_SHEET_ID:
        return []

    try:
        sheet = _client().open_by_key(WATCHLIST_SHEET_ID).worksheet(FEEDBACK_TAB)
    except gspread.exceptions.WorksheetNotFound:
        logger.info(
            f"{FEEDBACK_TAB} tab not found; skipping feedback enrichment. "
            f"Wire up the Google Form per README 'Feedback Loop' to enable."
        )
        return []

    try:
        rows = sheet.get_all_records()
    except gspread.exceptions.GSpreadException as e:
        logger.warning(f"Failed to read {FEEDBACK_TAB}: {e}")
        return []

    cutoff = datetime.now() - timedelta(days=days)

    out: list[dict] = []
    for row in rows:
        ts_raw = str(row.get("Timestamp") or row.get("timestamp") or "").strip()
        if not ts_raw:
            continue
        try:
            ts = datetime.strptime(ts_raw, "%m/%d/%Y %H:%M:%S")
        except ValueError:
            try:
                ts = datetime.fromisoformat(ts_raw)
            except ValueError:
                continue
        if ts < cutoff:
            continue

        vendor = str(row.get("vendor_name") or row.get("Vendor") or "").strip()
        if not vendor:
            continue

        out.append(
            {
                "timestamp": ts.isoformat(),
                "vendor_name": vendor,
                "reaction": str(row.get("reaction") or row.get("Reaction") or "").strip(),
                "free_text": str(row.get("free_text") or row.get("Notes") or "").strip(),
                "source_url": str(row.get("source_url") or "").strip(),
            }
        )
    return out
