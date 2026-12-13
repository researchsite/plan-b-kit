"""Optional supplement: facts from the Plumbing Plan B Library (plumbing-kb, a static JSON API).

It only ADDS to a plan and is never its source:
- off unless PLUMBING_KB_URL is set
- any problem (network, bad JSON, no clear match) returns None, so the response is unchanged
- matches on brand, model or part number, or a distinctive part phrase, never on vague words
  (same rules as fetch-agent/kb_supplement.py; do not loosen them)
- an unclear match (several parts fit) gives links only, no specifics
- no AI calls; user text is never logged
"""
from __future__ import annotations

import logging
import re
import time

import httpx

from .config import get_settings

log = logging.getLogger("planb.kb")

LABEL = "Extra from the Plumbing Plan B Library (reference data, adds to the plan above)"
MAX_HIGHLIGHTS = 2

DOWN_PAUSE_SECONDS = 60
_cache: dict = {"at": 0.0, "index": None, "tools": {}, "fixtures": {}, "down_until": 0.0}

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


def _get(url: str, timeout: float):
    """One GET of a static JSON file. Tests replace this function; they never use the network."""
    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    response.raise_for_status()
    return response.json()


def _fresh(settings) -> bool:
    return _cache["index"] is not None and time.time() - _cache["at"] <= settings.kb_cache_seconds


def _load_index(settings) -> list[dict]:
    if not _fresh(settings):
        _cache.update(index=_get(f"{settings.kb_url}/v1/fixtures_index.json", settings.kb_timeout),
                      at=time.time(), tools={}, fixtures={})
    return _cache["index"]


def _tool_names(settings) -> dict[str, str]:
    """tool_id -> name. Optional: if the catalog is unavailable the rescue names are simply skipped."""
    if not _cache["tools"]:
        try:
            data = _get(f"{settings.kb_url}/v1/tools_catalog.json", settings.kb_timeout)
            _cache["tools"] = {t["tool_id"]: t["canonical_name"] for t in data["tools"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return {}
    return _cache["tools"]


def _fixture(settings, fixture_id: str) -> dict:
    if fixture_id not in _cache["fixtures"]:
        _cache["fixtures"][fixture_id] = _get(f"{settings.kb_url}/v1/fixtures/{fixture_id}.json", settings.kb_timeout)
    return _cache["fixtures"][fixture_id]


def _part_name(row: dict) -> str:
    return f"{row['brand']} {row['model_series']}".strip()


def _fixture_ref(row: dict, base: str) -> dict:
    return {"fixture_id": row["fixture_id"], "part": _part_name(row),
            "oem_part_number": row.get("oem_part_number", ""),
            "part_number_verified": bool(row.get("part_number_verified")),
            "url": f"{base}/#{row['fixture_id']}",
            "requires_attribution": bool(row.get("requires_attribution"))}


def _highlight(failure: dict, tool_names: dict[str, str]) -> dict:
    sources = [{k: str(s.get(k, "")) for k in ("source_title", "source_url", "source_author",
                                              "source_license", "license_url")}
               for s in failure.get("sources", []) if isinstance(s, dict)]
    return {"title": str(failure["title"]), "likelihood": str(failure.get("likelihood", "")),
            "point_of_no_return": str(failure.get("point_of_no_return_warning", "")),
            "plan_b_steps": [str(s) for s in failure.get("contingency_steps", [])],
            "rescue_tools": [tool_names[i] for i in failure.get("rescue_tool_ids", []) if i in tool_names],
            "sources": sources}


def enabled() -> bool:
    return bool(get_settings().kb_url)


def lookup(user_text: str, what_i_see: str = "", fixture_details: str = "") -> dict | None:
    """The `library` block for a plan, or None. Never raises."""
    settings = get_settings()
    if not settings.kb_url or time.time() < _cache["down_until"]:
        return None
    try:
        text = " ".join(part for part in (user_text, what_i_see, fixture_details) if part)
        rows = match_fixtures(text, _load_index(settings))
        if not rows:
            return None
        base = settings.kb_url
        if len(rows) > 1:  # ambiguous: links only
            return {"label": LABEL, "ambiguous": True, "highlights": [],
                    "fixtures": [_fixture_ref(r, base) for r in rows]}
        fixture = _fixture(settings, rows[0]["fixture_id"])
        failures = [f for task in fixture["tasks"] for f in task["failure_modes"]]
        failures.sort(key=lambda f: f.get("likelihood") != "high")
        names = _tool_names(settings)
        lic = fixture.get("license") or {}
        return {"label": LABEL, "ambiguous": False,
                "fixtures": [_fixture_ref(rows[0], base)],
                "highlights": [_highlight(f, names) for f in failures[:MAX_HIGHLIGHTS]],
                "license": {"dataset_license": str(lic.get("dataset_license", "")),
                            "dataset_license_url": str(lic.get("dataset_license_url", "")),
                            "required_notice": str(lic.get("required_notice", "")),
                            "disclaimer": str(lic.get("disclaimer", "")),
                            "stop_and_call_pro": [str(s) for task in fixture["tasks"]
                                                  for s in task.get("stop_and_call_pro", [])][:4]}}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.warning("Library lookup failed: %s", type(exc).__name__)  # error type only, never user text
        _cache["down_until"] = time.time() + DOWN_PAUSE_SECONDS  # don't make every request wait on a dead site
        return None


TOPICS = {  # Library category -> plain-language topic for the filter chips
    "shower_valve_cartridge": "Shower", "shower_arm": "Shower",
    "faucet_cartridge": "Faucet", "faucet_install": "Faucet",
    "toilet_fill_valve": "Toilet", "toilet_flange": "Toilet",
    "sink_drain": "Drains", "tub_drain": "Drains",
    "supply_stop_valve": "Pipes and valves", "shutoff_valve_stem": "Pipes and valves",
    "pex_connection": "Pipes and valves",
}


def parts() -> list[dict]:
    """Known parts for the 'pick your part' chips. Each `query` is text that matches exactly that part.
    Empty list when the Library is off or unreachable. Never raises."""
    settings = get_settings()
    if not settings.kb_url or time.time() < _cache["down_until"]:
        return []
    try:
        out = []
        for row in _load_index(settings):
            generic = row["brand"].lower() == "generic"
            name = row["model_series"] if generic else f"{row['brand']} {row['model_series']}"
            query = (row["fixture_id"].replace("_", " ") if generic
                     else f"{row['brand']} {row['model_series']} {row['oem_part_number']}".split(";")[0])
            out.append({"fixture_id": row["fixture_id"], "label": name.split(" (")[0][:60],
                        "topic": TOPICS.get(row.get("category", ""), "Other"),
                        "failure_count": int(row.get("failure_count", 0)), "query": query})
        return out
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.warning("Library parts failed: %s", type(exc).__name__)
        _cache["down_until"] = time.time() + DOWN_PAUSE_SECONDS
        return []


def status() -> dict:
    """Small health report for /api/library/status. Never raises."""
    settings = get_settings()
    if not settings.kb_url:
        return {"enabled": False}
    try:
        meta = _get(f"{settings.kb_url}/v1/meta.json", settings.kb_timeout)
        return {"enabled": True, "ok": True, "api_version": meta.get("api_version"),
                "counts": meta.get("counts", {}), "license": meta.get("license", {})}
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        log.warning("Library status failed: %s", type(exc).__name__)
        return {"enabled": True, "ok": False}
