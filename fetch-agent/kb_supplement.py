"""Optional extra for the chat agent: facts from the Plumbing Plan B Library (plumbing-kb).

This only ADDS to the planner's answer. It is never the source of the plan:
- off unless PLUMBING_KB_URL is set (the GitHub Pages site of plumbing-kb)
- any problem (network, bad JSON, no clear match) returns None, so the reply is unchanged
- it matches on brand, model or part number, or a distinctive part phrase, never on vague words
- an unclear match (several parts fit) only shows links, no specifics
"""
from __future__ import annotations

import os
import re
import time

import httpx

KB_URL = os.environ.get("PLUMBING_KB_URL", "").rstrip("/")
KB_TIMEOUT = 3  # seconds per request; the agent already waits on the planner in parallel
CACHE_SECONDS = 3600
_cache: dict = {"at": 0.0, "index": None}

# Words too common to identify a part.
GENERIC = {"generic", "series", "single", "handle", "shower", "valve", "cartridge", "faucet", "toilet", "sink",
           "kitchen", "tub", "pressure", "balance", "balancing", "unit", "and", "the", "for", "dual", "function",
           "family", "magnum", "copper", "inch", "half", "temperature", "volume", "multichoice", "monitor"}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 2}


def _identifiers(row: dict) -> tuple[set[str], set[str]]:
    """(strong, phrase) tokens. Strong = brand, model-name and part-number words; phrase = words of a generic part's name."""
    brand = row["brand"].lower()
    name = _tokens(row["model_series"]) | _tokens(row["oem_part_number"]) | _tokens(row["fixture_id"].replace("_", " "))
    if brand == "generic":
        return set(), {t for t in name if t not in GENERIC and not t.isdigit() and t != "na" and len(t) >= 3}
    strong = {brand} | {t for t in name if t not in GENERIC and ((any(c.isdigit() for c in t) and len(t) >= 3) or len(t) >= 4)}
    return strong, set()


def match_fixtures(text: str, index: list[dict], limit: int = 2) -> list[dict]:
    """Return the best-matching rows (several only when they tie). Empty list = no clear match."""
    words = _tokens(text)
    scored = []
    for row in index:
        strong, phrase = _identifiers(row)
        hit_strong = strong & words
        hit_phrase = phrase & words
        if strong and not (row["brand"].lower() in words or hit_strong - {row["brand"].lower()}):
            continue
        if not strong and len(hit_phrase) < 2:
            continue
        # a model number or part number is worth more than a brand name
        score = 3 * len([t for t in hit_strong if any(c.isdigit() for c in t)]) + len(hit_strong) + 2 * len(hit_phrase)
        if score:
            scored.append((score, row))
    if not scored:
        return []
    top = max(s for s, _ in scored)
    best = [r for s, r in scored if s == top]
    return best[:limit]


def format_supplement(rows: list[dict], fixture: dict | None, base: str) -> str:
    head = "📚 **Extra from the Plumbing Plan B Library** (reference data that adds to the plan above; check part numbers with the maker)"
    if len(rows) != 1 or fixture is None:
        links = "\n".join(f"- {r['brand']} {r['model_series']}: {base}/#{r['fixture_id']}" for r in rows)
        return f"{head}\nThese parts might be yours. Check the model, then read what goes wrong:\n{links}"
    lines = [head, f"**{fixture['brand']} {fixture['model_series']}** (part {fixture['oem_part_number']})"]
    failures = [f for t in fixture["tasks"] for f in t["failure_modes"]]
    failures.sort(key=lambda f: f.get("likelihood") != "high")
    shown = failures[:2]
    for f in shown:
        lines.append(f"- {f['title']}. Point of no return: {f['point_of_no_return_warning']}")
    credits = list(dict.fromkeys(
        f"{x['source_author']} ({x['source_license']}) {x['source_url']}" for f in shown for x in f.get("sources", [])))
    if credits:  # CC BY-SA: credit every source behind what we show
        notice = (fixture.get("license") or {}).get("required_notice", "Learned from community answers on DIY Stack Exchange (CC BY-SA).")
        lines.append(f"Credit: {notice}")
        lines.extend(f"- {c}" for c in credits)
    lines.append(f"Full details: {base}/#{fixture['fixture_id']}")
    return "\n".join(lines)


async def _get(client: httpx.AsyncClient, url: str):
    r = await client.get(url)
    r.raise_for_status()
    return r.json()


async def kb_supplement(text: str, base: str | None = None) -> str | None:
    """Text to append to the agent's reply, or None. Never raises."""
    base = (base if base is not None else KB_URL).rstrip("/")
    if not base:
        return None
    try:
        async with httpx.AsyncClient(timeout=KB_TIMEOUT, follow_redirects=True) as client:
            if _cache["index"] is None or time.time() - _cache["at"] > CACHE_SECONDS:
                _cache["index"], _cache["at"] = await _get(client, f"{base}/v1/fixtures_index.json"), time.time()
            rows = match_fixtures(text, _cache["index"])
            if not rows:
                return None
            fixture = await _get(client, f"{base}/v1/fixtures/{rows[0]['fixture_id']}.json") if len(rows) == 1 else None
        return format_supplement(rows, fixture, base)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
