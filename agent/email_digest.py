"""
Email digest. Weekly HTML email of top vendor/tool findings.
Branded with Studio Resonate visual identity (March 2025 guidelines).

Brand: black/white primary, purple (#7833B3) accent, Arial (GT America fallback), dot motif.
"""
import logging
import re
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from agent import db
from agent.config import EMAIL_FROM, EMAIL_TO, EMAIL_PASSWORD, EMAIL_SMTP_HOST, EMAIL_SMTP_PORT

logger = logging.getLogger(__name__)

TOP_N         = 12
MAX_PER_VENDOR = 1

RECOMMENDATION_ORDER = ["integrate", "evaluate", "watch"]
PURPLE = "#7833B3"

RISK_BORDER = {"high": "#c0392b", "medium": "#d4820a"}
RISK_LABEL  = {"high": "HIGH RISK", "medium": "MEDIUM RISK"}

# Simple uniform dot row as header divider
DOT_ROW = "&nbsp;".join(
    [f'<span style="color:{PURPLE};font-size:7px;line-height:1;">&#9679;</span>'] * 28
)


# ── helpers ──────────────────────────────────────────────────────────────────

def _truncate(text: str, limit: int = 600) -> str:
    """Safety cap only -- truncates at a word boundary if text is truly excessive."""
    if not text or len(text) <= limit:
        return text
    truncated = text[:limit].rsplit(" ", 1)[0]
    return truncated.rstrip(".,;:") + "…"


def _normalize(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", title.lower())


def _dedupe(items: list[dict]) -> list[dict]:
    vendor_counts: dict[str, int] = {}
    pass1 = []
    for item in items:
        vendor = (item.get("vendor_name") or item.get("tool_name") or "unknown").lower().strip()
        if vendor_counts.get(vendor, 0) < MAX_PER_VENDOR:
            pass1.append(item)
            vendor_counts[vendor] = vendor_counts.get(vendor, 0) + 1

    seen: list[set] = []
    result = []
    for item in pass1:
        words = {w for w in _normalize(item.get("title") or item.get("what_changed") or "").split() if len(w) > 3}
        if not any(len(words & s) >= 4 for s in seen):
            result.append(item)
            seen.append(words)
    return result


def _stars(n: int) -> str:
    f = f'<span style="color:{PURPLE};font-size:14px;line-height:1;">&#9733;</span>'
    e = '<span style="color:#d0d0d0;font-size:14px;line-height:1;">&#9733;</span>'
    return (f * n) + (e * (5 - n))


# ── card ─────────────────────────────────────────────────────────────────────

def _format_card(item: dict) -> str:
    vendor   = item.get("vendor_name") or item.get("tool_name") or "Unknown"
    category = item.get("category") or ""
    score    = item.get("sr_relevance_score") or 0
    what     = _truncate(item.get("what_changed") or "")
    angle    = _truncate(item.get("sr_angle") or "")
    risk     = item.get("vendor_risk") or "unknown"
    risk_rat = _truncate(item.get("vendor_risk_rationale") or "", 300)
    funding  = item.get("funding_stage") or ""
    total_f  = item.get("total_funding_known") or ""
    url      = item.get("source_url") or "#"
    source   = item.get("source") or ""

    if any(x in vendor.lower() for x in ["404", "not found"]):
        return ""
    if any(x in what.lower() for x in ["404 error", "broken link", "error page"]):
        return ""

    # Category pill
    cat_html = ""
    if category:
        cat_html = (
            f'&ensp;<span style="background:#f0f0f0;color:#666;padding:2px 9px;'
            f'border-radius:10px;font-size:11px;font-family:Arial,sans-serif;">'
            f'{category}</span>'
        )

    # Risk row
    risk_html = ""
    if risk in RISK_BORDER and risk_rat:
        bc = RISK_BORDER[risk]
        bl = RISK_LABEL[risk]
        risk_html = f"""
        <tr><td style="padding:10px 20px 0 20px;">
          <table width="100%" cellpadding="0" cellspacing="0">
            <tr><td style="border-left:3px solid {bc};padding:6px 10px;">
              <span style="display:inline-block;background:{bc};color:#fff;
                           font-size:9px;font-weight:700;letter-spacing:0.5px;
                           text-transform:uppercase;padding:2px 7px;border-radius:9px;
                           margin-right:5px;font-family:Arial,sans-serif;">{bl}</span>
              <span style="font-size:12px;color:#777;line-height:1.5;
                           font-family:Arial,sans-serif;">{risk_rat}</span>
            </td></tr>
          </table>
        </td></tr>"""

    # What happened (light context text)
    what_html = ""
    if what:
        what_html = f"""
        <tr><td style="padding:10px 20px 0 20px;">
          <p style="margin:0;font-size:13px;color:#555;line-height:1.65;
                    font-family:Arial,sans-serif;">{what}</p>
        </td></tr>"""

    # SR angle -- the visual centrepiece of each card
    angle_html = ""
    if angle:
        angle_html = f"""
        <tr><td style="padding:10px 20px 0 20px;">
          <table width="100%" cellpadding="0" cellspacing="0"
                 style="background:#f9f6fd;border-left:3px solid {PURPLE};border-radius:0 4px 4px 0;">
            <tr><td style="padding:10px 14px;">
              <p style="margin:0 0 4px 0;font-size:10px;font-weight:700;color:{PURPLE};
                        letter-spacing:1.5px;text-transform:uppercase;
                        font-family:Arial,sans-serif;">SR Angle</p>
              <p style="margin:0;font-size:13px;color:#222;line-height:1.65;
                        font-family:Arial,sans-serif;">{angle}</p>
            </td></tr>
          </table>
        </td></tr>"""

    # Footer meta
    f_parts = []
    if funding and funding not in ("unknown", ""):
        f_str = funding.replace("-", " ").title()
        if total_f and total_f not in ("unknown", ""):
            f_str += f" &middot; {total_f}"
        f_parts.append(f'<span style="color:#aaa;">Funding: {f_str}</span>')
    f_parts.append(
        f'<a href="{url}" style="color:#000;font-weight:700;text-decoration:none;'
        f'font-family:Arial,sans-serif;">Read more &rarr;</a>'
    )
    if source:
        f_parts.append(f'<span style="color:#ccc;">{source}</span>')
    meta = " &nbsp;&middot;&nbsp; ".join(f_parts)

    return f"""
    <table width="100%" cellpadding="0" cellspacing="0"
           style="background:#fff;border:1px solid #e4e4e4;border-radius:6px;
                  margin-bottom:10px;border-collapse:separate;">
      <!-- vendor header -->
      <tr><td style="padding:16px 20px 0 20px;">
        <table width="100%" cellpadding="0" cellspacing="0">
          <tr>
            <td style="vertical-align:middle;">
              <span style="font-size:17px;font-weight:800;color:#000;
                           font-family:Arial,sans-serif;">{vendor}</span>{cat_html}
            </td>
            <td align="right" style="vertical-align:middle;padding-left:8px;white-space:nowrap;">
              {_stars(score)}
            </td>
          </tr>
        </table>
      </td></tr>
      {risk_html}
      {what_html}
      {angle_html}
      <!-- footer -->
      <tr><td style="padding:12px 20px 14px 20px;">
        <table width="100%" cellpadding="0" cellspacing="0">
          <tr><td style="border-top:1px solid #f0f0f0;padding-top:10px;
                         font-size:12px;font-family:Arial,sans-serif;">
            {meta}
          </td></tr>
        </table>
      </td></tr>
    </table>"""


# ── full email ────────────────────────────────────────────────────────────────

def _build_html(items: list[dict]) -> str:
    high_risk  = [i for i in items if i.get("vendor_risk") == "high"]
    week_label = datetime.now().strftime("%B %d, %Y")

    summary = f'<strong>{len(items)} findings</strong> this week'
    if high_risk:
        n = len(high_risk)
        summary += (
            f'&ensp;&middot;&ensp;'
            f'<span style="color:#c0392b;font-weight:600;">'
            f'{n} high-risk vendor{"s" if n > 1 else ""} flagged</span>'
        )

    grouped: dict[str, list] = {r: [] for r in RECOMMENDATION_ORDER}
    for item in items:
        rec = item.get("recommendation") or "watch"
        if rec in grouped:
            grouped[rec].append(item)

    sections_html = ""
    for rec in RECOMMENDATION_ORDER:
        section_items = grouped.get(rec, [])
        if not section_items:
            continue
        cards = "".join(_format_card(i) for i in section_items)
        if not cards.strip():
            continue
        sections_html += f"""
        <tr><td style="padding:24px 0 10px 0;">
          <span style="display:inline-block;background:{PURPLE};color:#fff;
                       padding:4px 16px;border-radius:3px;font-size:10px;
                       font-weight:700;letter-spacing:2px;text-transform:uppercase;
                       font-family:Arial,sans-serif;">{rec.upper()}</span>
        </td></tr>
        <tr><td>{cards}</td></tr>"""

    return f"""<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background:#ebebeb;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#ebebeb;">
<tr><td align="center" style="padding:28px 12px;">

  <table width="580" cellpadding="0" cellspacing="0"
         style="max-width:580px;border-collapse:separate;">

    <!-- ── HEADER ── -->
    <tr><td style="background:#000;border-radius:8px 8px 0 0;padding:28px 32px 24px 32px;">
      <!-- wordmark -->
      <table cellpadding="0" cellspacing="0" style="margin-bottom:18px;">
        <tr>
          <td style="vertical-align:middle;padding-right:10px;">
            <span style="display:inline-block;background:#fff;color:#000;
                         font-size:10px;font-weight:900;padding:4px 6px;
                         border-radius:3px;letter-spacing:-0.5px;
                         font-family:Arial,sans-serif;">SR</span>
          </td>
          <td style="vertical-align:middle;">
            <span style="font-size:12px;color:#999;font-weight:600;
                         letter-spacing:1px;text-transform:uppercase;
                         font-family:Arial,sans-serif;">Studio Resonate</span>
          </td>
        </tr>
      </table>
      <!-- dot motif divider -->
      <div style="margin-bottom:16px;letter-spacing:2px;">{DOT_ROW}</div>
      <!-- title -->
      <p style="margin:0 0 4px 0;font-size:30px;font-weight:800;color:#fff;
                letter-spacing:-0.5px;font-family:Arial,sans-serif;">Tool Radar</p>
      <p style="margin:0;font-size:13px;color:#666;font-family:Arial,sans-serif;">{week_label}</p>
    </td></tr>

    <!-- ── SUMMARY BAR ── -->
    <tr><td style="background:#fff;padding:13px 32px;border-bottom:1px solid #eee;">
      <p style="margin:0;font-size:13px;color:#444;font-family:Arial,sans-serif;">{summary}</p>
    </td></tr>

    <!-- ── BODY ── -->
    <tr><td style="background:#f4f4f4;padding:4px 32px 32px 32px;">
      <table width="100%" cellpadding="0" cellspacing="0">
        {sections_html}
      </table>
    </td></tr>

    <!-- ── FOOTER ── -->
    <tr><td style="background:#000;border-radius:0 0 8px 8px;padding:16px 32px;">
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td style="font-size:11px;color:#555;font-family:Arial,sans-serif;">
            Tool Radar &nbsp;&middot;&nbsp; Studio Resonate &nbsp;&middot;&nbsp; Sirius XM Media
          </td>
          <td align="right">
            <span style="display:inline-block;background:#222;color:#666;
                         font-size:9px;font-weight:700;padding:3px 6px;
                         border-radius:2px;font-family:Arial,sans-serif;
                         letter-spacing:0.5px;">SR</span>
          </td>
        </tr>
      </table>
    </td></tr>

  </table>

</td></tr>
</table>
</body>
</html>"""


# ── send ──────────────────────────────────────────────────────────────────────

def send(days: int = 7) -> None:
    if not all([EMAIL_FROM, EMAIL_TO, EMAIL_PASSWORD]):
        logger.warning("Email not configured -- set EMAIL_FROM, EMAIL_TO, EMAIL_PASSWORD in .env")
        return

    items = db.get_recent_vendors(days=days)
    if not items:
        logger.info("No new vendor findings to email.")
        return

    items = [i for i in items if i.get("recommendation") != "ignore"]
    items = sorted(items, key=lambda x: x.get("sr_relevance_score") or 0, reverse=True)
    items = _dedupe(items)[:TOP_N]

    week_label = datetime.now().strftime("%b %d, %Y")
    subject    = f"Tool Radar -- {week_label} ({len(items)} findings)"
    html       = _build_html(items)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = EMAIL_FROM
    msg["To"]      = EMAIL_TO
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(EMAIL_SMTP_HOST, EMAIL_SMTP_PORT) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.login(EMAIL_FROM, EMAIL_PASSWORD)
        smtp.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())

    logger.info(f"Email digest sent to {EMAIL_TO}: {len(items)} items")
