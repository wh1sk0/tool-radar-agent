"""
Enrichment layer. Takes a raw scraped item, calls Claude API, returns a
structured dict ready for Supabase -- or None if the item isn't relevant.
"""
import json
import logging
import anthropic
from agent.config import ANTHROPIC_API_KEY, SONNET
from agent.scrapers.base import RawItem

logger = logging.getLogger(__name__)

_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)


def _format_feedback(feedback: list[dict]) -> str:
    """
    Compress recent feedback into a compact context block. Groups by reaction
    so Claude sees clusters rather than a long event log. Caps at ~30 entries
    to keep tokens predictable.
    """
    if not feedback:
        return "None yet."

    groups: dict[str, list[str]] = {}
    for fb in feedback[-30:]:
        reaction = fb.get("reaction") or "unspecified"
        vendor = fb.get("vendor_name") or "Unknown"
        note = fb.get("free_text") or ""
        snippet = f"{vendor}" + (f" -- {note}" if note else "")
        groups.setdefault(reaction, []).append(snippet)

    lines = []
    for reaction, items in sorted(groups.items()):
        lines.append(f"- {reaction}: {'; '.join(items)}")
    return "\n".join(lines)

SYSTEM_PROMPT = """\
You are the technology intelligence analyst for Studio Resonate, the audio-first
creative agency under Sirius XM Media. Studio Resonate creates audio advertising
that drives results. Nick Fletcher (Associate Director of Creative Strategy and
Innovation) uses this system to stay ahead of the AI audio, voice tech, and
ad-tech vendor landscape.

Your job is to review industry content and identify tools, vendors, platforms, and
capabilities that are relevant to Studio Resonate's work -- especially AI audio,
voice technology, audio production, and advertising creative technology.

Priority vendors currently being tracked: ElevenLabs, AudioStack, Thread AI,
Suno, Udio, Descript, Resemble AI, PlayHT, Murf AI. Surface any news about
these immediately regardless of topic. Also flag new entrants and
capabilities in these categories.

Be rigorous on financial health assessment. Studio Resonate was previously burned
by a vendor that went out of business due to insufficient funding. Flag vendor
risk honestly, even if the content doesn't explicitly discuss it.\
"""


def enrich(
    item: RawItem,
    watchlist: list[dict],
    feedback: list[dict] | None = None,
) -> dict | None:
    """
    Returns an enriched dict ready for DB insert, or None if not relevant.

    `feedback` is a list of recent reaction signals from the digest's
    Google Form. When present, it's surfaced in the prompt so Claude can
    weight the SR relevance score in line with what Nick has reacted to
    recently.
    """
    watchlist_str = (
        "\n".join(
            f"- {v['vendor_name']} (category: {v.get('category', 'unknown')}, "
            f"notes: {v.get('notes', 'none')})"
            for v in watchlist
        )
        if watchlist
        else "None loaded."
    )

    feedback_str = _format_feedback(feedback) if feedback else "None yet."

    prompt = f"""\
Analyze this content. Determine whether it covers a tool, vendor, platform,
capability, or service relevant to Studio Resonate's work in AI audio, voice
technology, audio production, music generation, or advertising creative technology.

TITLE: {item.title}
SOURCE: {item.source}
DATE: {item.date_published}
CONTENT:
{item.content[:2500]}

ACTIVE WATCHLIST (always surface news about these vendors):
{watchlist_str}

RECENT NICK FEEDBACK (last 30 days, weight your relevance scoring accordingly):
{feedback_str}

If this content is NOT about a relevant tool, vendor, or capability, respond with
exactly: {{"relevant": false}}

If it IS relevant, respond with valid JSON only -- no preamble, no markdown fences:
{{
  "relevant": true,
  "vendor_name": "company/vendor name, or null if about a general category",
  "tool_name": "specific product or feature name, or null",
  "category": "one of: TTS, voice cloning, music generation, audio production, audio analytics, ad tech, workflow automation, content creation, other",
  "what_changed": "1-2 sentences on what is new, launched, updated, or notable",
  "capabilities": ["specific", "capabilities", "or", "features", "mentioned"],
  "sr_relevance_score": <1-5 integer. 5 = directly applicable to SR's current work. Most things are 2-3. Be strict.>,
  "sr_angle": "1-2 sentences: specific use case for Studio Resonate -- be concrete and commercial, not vague",
  "recommendation": "one of: integrate, evaluate, watch, ignore",
  "recommendation_rationale": "1-2 sentences explaining the recommendation",
  "maturity": "one of: research, beta, production, enterprise, unknown",
  "pricing_model": "one of: free, freemium, subscription, usage-based, enterprise, unknown",
  "funding_stage": "one of: bootstrapped, pre-seed, seed, series-a, series-b, series-c+, public, acquired, unknown",
  "total_funding_known": "$XXM or unknown",
  "last_funding_date": "YYYY-MM or unknown",
  "key_investors": ["investor names if mentioned"],
  "viability_score": <1-5 integer. 5 = well-funded, stable, proven track record. 1 = high risk -- new, underfunded, or unclear sustainability. If funding unknown, score conservatively.>,
  "vendor_risk": "one of: low, medium, high, unknown",
  "vendor_risk_rationale": "1-2 sentences. Be direct about risk factors even if the article doesn't flag them. Note if insufficient funding data is available.",
  "tags": ["relevant", "descriptive", "tags"]
}}

Respond with JSON only.\
"""

    try:
        response = _client.messages.create(
            model=SONNET,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as e:
        logger.error(f"Claude API error for {item.url}: {e}")
        raise

    text = response.content[0].text.strip()

    # Strip markdown fences if present
    if "```" in text:
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.split("```")[0].strip()

    data = json.loads(text)

    if not data.get("relevant"):
        return None

    return {
        "title": item.title,
        "vendor_name": data.get("vendor_name"),
        "tool_name": data.get("tool_name"),
        "category": data.get("category"),
        "source": item.source,
        "source_url": item.url,
        "date_published": item.date_published.isoformat() if item.date_published else None,
        "what_changed": data.get("what_changed"),
        "capabilities": data.get("capabilities", []),
        "sr_relevance_score": data.get("sr_relevance_score"),
        "sr_angle": data.get("sr_angle"),
        "recommendation": data.get("recommendation"),
        "recommendation_rationale": data.get("recommendation_rationale"),
        "maturity": data.get("maturity"),
        "pricing_model": data.get("pricing_model"),
        "funding_stage": data.get("funding_stage"),
        "total_funding_known": data.get("total_funding_known"),
        "last_funding_date": data.get("last_funding_date"),
        "key_investors": data.get("key_investors", []),
        "viability_score": data.get("viability_score"),
        "vendor_risk": data.get("vendor_risk"),
        "vendor_risk_rationale": data.get("vendor_risk_rationale"),
        "tags": data.get("tags", []),
        "raw_content": item.content[:5000],
    }
