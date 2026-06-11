"""
Weekly Slack digest. Surfaces top vendor/tool findings from the past 7 days,
organized by recommendation tier and flagging vendor risk. Opens with a
Claude-written narrative lead synthesizing the week's themes.
"""
import httpx
import logging
import urllib.parse
import anthropic
from datetime import datetime
from agent import db
from agent.config import (
    ANTHROPIC_API_KEY,
    FEEDBACK_FORM_URL_TEMPLATE,
    SLACK_WEBHOOK_URL,
    SONNET,
)

_anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

logger = logging.getLogger(__name__)

TOP_N = 12

# Recommendation order for display
RECOMMENDATION_ORDER = ["integrate", "evaluate", "watch", "ignore"]
RECOMMENDATION_LABELS = {
    "integrate": "Integrate",
    "evaluate": "Evaluate",
    "watch": "Watch",
    "ignore": "Ignore",
}

RISK_EMOJI = {
    "low": "",
    "medium": " ⚠️",
    "high": " 🚨",
    "unknown": " ❓",
}

NARRATIVE_SYSTEM_PROMPT = """\
You are the editorial voice of Tool Radar, a weekly intelligence brief for
Studio Resonate -- the audio-first creative agency under SiriusXM Media.
Nick Fletcher is the reader.

Your job: write the lead paragraph(s) for this week's digest. You are not
listing every item. You are synthesizing what the week meant.

Rules:
- 2 to 4 short paragraphs. No bullets in the lead.
- Lead with the most consequential pattern, not the most recent item.
- If multiple items in the same category landed (TTS funding, music gen, etc.),
  group them into a single beat rather than listing them.
- Be direct and commercial. Studio Resonate cares about: scaled audio
  production, AI voice quality, vendor financial health, and competitive moves
  by tracked vendors (especially ElevenLabs and AudioStack).
- Flag vendor risk where relevant. If anything looks like a Narrative AI
  pattern (underfunded, unproven), say so.
- No corporate jargon. No em dashes. No emojis.
- Third person, present tense. Refer to Studio Resonate as "SR" if needed for
  brevity, otherwise spell it out.
- Close with a one-line read on what to do this week (skim, evaluate vendor X,
  ignore noise, etc.) only if the items genuinely warrant action. If the week
  is quiet, say so honestly.\
"""


def _generate_narrative_lead(items: list[dict], week_label: str) -> str:
    """
    Ask Claude to synthesize the week's items into an editorial lead.
    Returns Slack mrkdwn-formatted prose. Falls back to a one-line summary on
    failure so a Claude API hiccup never breaks the digest.
    """
    item_blurbs = []
    for item in items:
        vendor = item.get("vendor_name") or item.get("tool_name") or "Unknown"
        category = item.get("category") or "uncategorized"
        what = item.get("what_changed") or ""
        rec = item.get("recommendation") or "watch"
        risk = item.get("vendor_risk") or "unknown"
        funding = item.get("funding_stage") or "unknown"
        relevance = item.get("sr_relevance_score") or 0
        item_blurbs.append(
            f"- {vendor} ({category}, rec={rec}, risk={risk}, funding={funding}, "
            f"sr_relevance={relevance}): {what}"
        )

    items_str = "\n".join(item_blurbs)

    user_prompt = f"""\
Week ending {week_label}. Here are this week's findings:

{items_str}

Write the editorial lead for the digest. Follow the rules in your system prompt.\
"""

    try:
        response = _anthropic_client.messages.create(
            model=SONNET,
            max_tokens=600,
            system=NARRATIVE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text.strip()
    except Exception as e:
        logger.warning(f"Narrative lead generation failed, falling back: {e}")
        return f"_{len(items)} findings this week. Narrative lead unavailable -- see items below._"


def _format_item(item: dict) -> str:
    vendor = item.get("vendor_name") or item.get("tool_name") or "Unknown"
    category = item.get("category") or ""
    relevance = item.get("sr_relevance_score") or 0
    stars = "★" * relevance
    what_changed = item.get("what_changed") or ""
    sr_angle = item.get("sr_angle") or ""
    rationale = item.get("recommendation_rationale") or ""
    risk = item.get("vendor_risk") or "unknown"
    risk_note = RISK_EMOJI.get(risk, "")
    risk_rationale = item.get("vendor_risk_rationale") or ""
    funding = item.get("funding_stage") or "unknown"
    total_funding = item.get("total_funding_known") or "unknown"
    url = item.get("source_url") or ""
    source = item.get("source") or ""

    lines = [
        f"*{vendor}* -- _{category}_ {stars}{risk_note}",
        what_changed,
        f"*SR angle:* {sr_angle}",
        f"*Why:* {rationale}",
    ]

    if risk in ("medium", "high") and risk_rationale:
        lines.append(f"*Vendor risk ({risk}):* {risk_rationale}")

    if funding != "unknown" or total_funding != "unknown":
        funding_str = f"Funding: {funding}"
        if total_funding != "unknown":
            funding_str += f" ({total_funding})"
        lines.append(funding_str)

    footer = f"<{url}|Read more> · {source}"
    feedback_link = _feedback_link(vendor, url)
    if feedback_link:
        footer += f" · <{feedback_link}|Tell radar>"
    lines.append(footer)

    return "\n".join(lines)


def _feedback_link(vendor: str, source_url: str) -> str:
    """
    Build a prefilled Google Form URL for this item. Returns "" if the
    template env var isn't set, so the digest still works pre-setup.
    """
    if not FEEDBACK_FORM_URL_TEMPLATE:
        return ""
    return (
        FEEDBACK_FORM_URL_TEMPLATE
        .replace("{vendor}", urllib.parse.quote(vendor))
        .replace("{url}", urllib.parse.quote(source_url))
    )


def send(days: int = 7) -> None:
    items = db.get_recent_vendors(days=days)

    if not items:
        logger.info("No new vendor findings to digest.")
        return

    # Filter out "ignore" from digest unless it's a watchlist vendor
    items = [i for i in items if i.get("recommendation") != "ignore"]
    items = sorted(items, key=lambda x: x.get("sr_relevance_score") or 0, reverse=True)[:TOP_N]

    # Group by recommendation
    grouped: dict[str, list] = {r: [] for r in RECOMMENDATION_ORDER if r != "ignore"}
    for item in items:
        rec = item.get("recommendation") or "watch"
        if rec in grouped:
            grouped[rec].append(item)

    # Count high-risk items for summary line
    high_risk = [i for i in items if i.get("vendor_risk") == "high"]

    week_label = datetime.now().strftime("%b %d, %Y")

    narrative = _generate_narrative_lead(items, week_label)

    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"Tool Radar -- {week_label}"},
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"_{len(items)} findings this week._"
                    + (f" *{len(high_risk)} high-risk vendor(s) flagged.*" if high_risk else "")
                ),
            },
        },
        {"type": "section", "text": {"type": "mrkdwn", "text": narrative}},
        {"type": "divider"},
    ]

    for rec in ["integrate", "evaluate", "watch"]:
        section_items = grouped.get(rec, [])
        if not section_items:
            continue

        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*{RECOMMENDATION_LABELS[rec].upper()}*",
            },
        })

        for item in section_items:
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": _format_item(item)},
            })
            blocks.append({"type": "divider"})

    response = httpx.post(SLACK_WEBHOOK_URL, json={"blocks": blocks})
    response.raise_for_status()
    logger.info(f"Digest sent: {len(items)} items")
