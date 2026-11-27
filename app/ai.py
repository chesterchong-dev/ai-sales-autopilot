"""Claude-powered marketing generation: keywords, articles, social posts, audit advice."""
import json
import os

import anthropic

MODEL = os.environ.get("MARKETING_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("MARKETING_EFFORT", "medium")

SYSTEM = (
    "You are the senior strategist at a top digital marketing agency. You write for real clients, "
    "so be specific to the business, its audience and location; avoid generic filler, clichés and "
    "unverifiable claims (no invented statistics, awards or testimonials). Follow current Google "
    "guidance: helpful, people-first content that shows experience and expertise."
)


class AIUnavailable(RuntimeError):
    pass


_client = None


def client():
    global _client
    if _client is None:
        try:
            _client = anthropic.Anthropic()
        except anthropic.AnthropicError as e:  # no credentials configured
            raise AIUnavailable("Set ANTHROPIC_API_KEY to enable AI features.") from e
    return _client


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _brief(c: dict) -> str:
    return (
        f"Client: {c['name']}\nWebsite: {c['website']}\nIndustry: {c['industry'] or 'unknown'}\n"
        f"Target audience: {c['audience'] or 'unknown'}\nLocation/market: {c['location'] or 'unknown'}\n"
        f"Brand tone: {c['tone']}\nCompetitors: {c['competitors'] or 'unknown'}\n"
        f"Main goal: {c.get('goal') or 'more qualified leads and sales'}\n"
        f"Monthly marketing budget: {c.get('budget') or 'unknown'}"
    )


def _call(prompt: str, schema: dict | None = None, max_tokens: int = 16000) -> str:
    output_config = {"effort": EFFORT}
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    try:
        resp = client().beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config=output_config,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError as e:
        raise AIUnavailable("The Anthropic API key was rejected.") from e
    except anthropic.RateLimitError as e:
        raise AIUnavailable("Rate limited by the Anthropic API, try again in a minute.") from e
    except anthropic.APIStatusError as e:
        raise AIUnavailable(f"Anthropic API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AIUnavailable("Could not reach the Anthropic API.") from e
    if resp.stop_reason == "refusal":
        raise AIUnavailable("The model declined this request; try rephrasing the client brief.")
    if resp.stop_reason == "max_tokens":
        raise AIUnavailable("The response was cut off; try a shorter request.")
    return "".join(b.text for b in resp.content if b.type == "text")


def _json(prompt: str, schema: dict, **kw) -> dict:
    return json.loads(_call(prompt, schema, **kw))


# ---------- keywords ----------

KEYWORD_SCHEMA = {
    "type": "object",
    "properties": {
        "keywords": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string"},
                    "cluster": {"type": "string"},
                    "intent": {"type": "string", "enum": ["informational", "commercial", "transactional", "navigational", "local"]},
                    "difficulty": {"type": "string", "enum": ["low", "medium", "high"]},
                    "priority": {"type": "integer"},
                    "content_idea": {"type": "string"},
                },
                "required": ["keyword", "cluster", "intent", "difficulty", "priority", "content_idea"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["keywords"],
    "additionalProperties": False,
}


def keywords(c: dict, seed: str, count: int = 25) -> list[dict]:
    prompt = (
        f"{_brief(c)}\n\nSeed topic: {seed or c['industry']}\n\n"
        f"Produce {count} keyword opportunities grouped into topic clusters. Mix head terms and long-tail "
        "questions, and include local-intent keywords if the client serves a location. 'difficulty' is your "
        "estimate of ranking difficulty for a small-to-mid business site. 'priority' is 1 (do first) to 5. "
        "'content_idea' is a specific page or article title that would target it."
    )
    return _json(prompt, KEYWORD_SCHEMA)["keywords"]


# ---------- content ----------

ARTICLE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "meta_description": {"type": "string"},
        "body_markdown": {"type": "string"},
    },
    "required": ["title", "meta_description", "body_markdown"],
    "additionalProperties": False,
}

KINDS = {
    "blog": "an SEO blog article of about 1,200-1,600 words with H2/H3 sections, a short FAQ section, and a call to action",
    "landing": "a conversion-focused landing page: hero headline, sub-headline, benefits, how it works, objections/FAQ, and CTAs",
    "brief": "a content brief for a writer: search intent, outline with H2/H3s, questions to answer, internal link ideas, word count",
    "email": "a marketing email: 3 subject line options, preview text, and the email body with one clear CTA",
    "gbp": "5 Google Business Profile posts (each under 1,500 characters) with a CTA",
}


def content(c: dict, kind: str, keyword: str, notes: str = "") -> dict:
    prompt = (
        f"{_brief(c)}\n\nWrite {KINDS[kind]}.\nPrimary keyword: {keyword}\n"
        f"Extra instructions: {notes or 'none'}\n\n"
        "Use the keyword naturally in the title, first paragraph and one H2. Title under 60 characters, "
        "meta description 140-155 characters. Return the body as Markdown. Mark any spot needing a real "
        "fact, price, photo or quote from the client as [CLIENT INPUT: ...] rather than inventing it."
    )
    return _json(prompt, ARTICLE_SCHEMA, max_tokens=24000)


# ---------- social ----------

SOCIAL_SCHEMA = {
    "type": "object",
    "properties": {
        "posts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "platform": {"type": "string"},
                    "text": {"type": "string"},
                    "hashtags": {"type": "string"},
                    "day_offset": {"type": "integer"},
                },
                "required": ["platform", "text", "hashtags", "day_offset"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["posts"],
    "additionalProperties": False,
}

PLATFORM_RULES = {
    "LinkedIn": "professional, insight-led, 120-250 words, line breaks, 3-5 hashtags",
    "Facebook": "conversational, 40-120 words, a question to drive comments, 1-3 hashtags",
    "Instagram": "visual-first caption with an image idea in [IMAGE: ...], 50-150 words, 8-15 hashtags",
    "X": "under 270 characters, punchy, 0-2 hashtags",
    "TikTok": "a 20-40 second video script with hook, beats and on-screen text, plus caption and 3-5 hashtags",
}


def social(c: dict, topic: str, platforms: list[str], days: int = 14, per_platform: int = 3) -> list[dict]:
    rules = "\n".join(f"- {p}: {PLATFORM_RULES[p]}" for p in platforms if p in PLATFORM_RULES)
    prompt = (
        f"{_brief(c)}\n\nCreate a {days}-day social media calendar about: {topic or 'the business and its services'}.\n"
        f"Write {per_platform} posts for each platform, following these rules:\n{rules}\n\n"
        "Vary the formats (tips, behind-the-scenes, customer problem/solution, offer, question). "
        f"'day_offset' is the day to publish, 0 to {days - 1}; spread posts out. Put hashtags only in 'hashtags'."
    )
    return _json(prompt, SOCIAL_SCHEMA)["posts"]


# ---------- audit advice ----------

def audit_advice(c: dict, result: dict) -> str:
    slim = {
        "score": result["score"],
        "issues": result["issues"],
        "broken_links": result["broken_links"][:20],
        "pages": [{k: p[k] for k in ("url", "title", "meta_description", "h1", "word_count", "issues")} for p in result["pages"][:25]],
    }
    prompt = (
        f"{_brief(c)}\n\nHere is an automated SEO audit of the client's site (JSON):\n{json.dumps(slim)}\n\n"
        "Write the action plan an agency would send the client, in Markdown: a 3-sentence executive summary, "
        "then a prioritized fix list (quick wins first) with the exact pages affected, and for each page with a "
        "missing or weak title/meta description, a suggested rewrite. Finish with 3 content opportunities."
    )
    return _call(prompt)


# ---------- strategy & ads (used by Autopilot) ----------

def strategy(c: dict, audit_result: dict | None, kws: list[dict]) -> str:
    audit_line = (f"Website SEO score {audit_result['score']}/100; top issues: "
                  + "; ".join(i["label"] for i in audit_result["issues"][:6])) if audit_result else "No audit available."
    kw_line = ", ".join(k["keyword"] for k in kws[:20]) or "none yet"
    prompt = (
        f"{_brief(c)}\n\n{audit_line}\nTarget keywords: {kw_line}\n\n"
        "Write the client's 90-day marketing strategy in Markdown, as an agency would present it:\n"
        "1. Positioning: who they serve, the core promise, 3 differentiators, and messaging pillars.\n"
        "2. Customer personas (2-3) with pains, objections and where they spend time online.\n"
        "3. Channel plan: SEO, content, Google Business Profile, social, paid search, paid social, email. "
        "For each say why, what to do, and how often. Drop channels that don't fit.\n"
        "4. Budget split as a table (percentages, plus amounts if a budget is given).\n"
        "5. A week-by-week 90-day action plan as a table (week, actions, owner: agency/client).\n"
        "6. KPIs with realistic 90-day targets and how to measure each.\n"
        "Be concrete and specific to this business."
    )
    return _call(prompt, max_tokens=24000)


def ads(c: dict, kws: list[dict]) -> str:
    buying = [k["keyword"] for k in kws if k.get("intent") in ("commercial", "transactional", "local")][:15] \
        or [k["keyword"] for k in kws[:15]]
    prompt = (
        f"{_brief(c)}\n\nBuyer-intent keywords: {', '.join(buying) or c['industry']}\n\n"
        "Create ready-to-launch ad campaigns in Markdown:\n"
        "## Google Search ads: 2-3 ad groups. For each: keywords (with match types), 15 headlines "
        "(each 30 characters or fewer), 4 descriptions (each 90 characters or fewer), and negative keywords.\n"
        "## Meta (Facebook/Instagram) ads: 3 ad variations, each with primary text, headline, description, "
        "CTA button, audience targeting suggestion, and an image/video concept.\n"
        "## Launch checklist: conversion tracking, landing page, starting daily budget and bid strategy.\n"
        "Count characters carefully; Google rejects longer headlines."
    )
    return _call(prompt, max_tokens=16000)
