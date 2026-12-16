"""Turns a photo (or a text description) into a Plan B repair plan.

Cost design: one small classification call per request. If the job is in the
curated knowledge base we merge the curated plan (human-checked once its verified flag is set) and make NO second call.
Only unknown jobs trigger a second, clearly labeled AI-generated call.
"""
from __future__ import annotations

from . import kb
from .knowledge import catalog_for_prompt, get_job
from .llm import LLM

CLASSIFY_SYSTEM = """You are the CLASSIFY step of Plan B Kit, a home DIY repair helper.
Look at the user's photo and/or description and decide which known repair job it is.

Known jobs:
{catalog}

Safety rule: set "safety" to "stop" for anything involving gas lines or appliances,
electrical panels or any wiring work beyond swapping a cover plate, roofs or ladders
above one storey, structural walls, suspected asbestos or mold over a large area,
water heaters, or active flooding/sparking/burning smells. Otherwise "ok".

Reply with ONLY this JSON, no prose:
{{"job_id": "<one known id or other>", "what_i_see": "<one short sentence>",
 "fixture_details": "<brand, style, age clues if visible, else empty>",
 "confidence": <0.0-1.0>, "safety": "ok|stop", "safety_reason": "<short or empty>"}}"""

GENERATE_SYSTEM = """You are Plan B Kit. Write a short DIY repair plan for a beginner.
The key feature: list what commonly goes WRONG mid-job and the cheap "Plan B" tool
that rescues it, so the person buys it on the first trip to the store.
Be concrete. Do not invent brand part numbers. Keep every string under 25 words.

Reply with ONLY this JSON, no prose:
{"name": "...", "difficulty": "easy|easy-medium|medium|hard", "time": "...",
 "tools": ["..."], "materials": ["..."],
 "goes_wrong": [{"problem": "...", "why": "...", "plan_b_tool": "...", "tip": "..."}],
 "stop_and_call_pro": "<when to stop and who to call>"}
Give 2-3 goes_wrong items."""

LOW_CONFIDENCE = 0.45


def _telemetry(step: str, result) -> dict:
    return {"step": step, "model": result.model, "latency_ms": result.latency_ms}


def _classify(llm: LLM, user_text: str, image_b64: str | None):
    system = CLASSIFY_SYSTEM.format(catalog=catalog_for_prompt())
    return llm.json_call(system, user_text, image_b64=image_b64, max_tokens=250)


STOP_HINT = ("Meant something safer, like only the air filter or a cosmetic part? Say exactly which "
             "part and I'll check again. Never open gas or electrical parts yourself.")


def build_plan(llm: LLM, user_text: str, image_b64: str | None = None, progress=None) -> dict:
    """`progress` (optional) gets a short plain-language line as each real step happens."""
    say = progress or (lambda _text: None)
    typed = (user_text or "").strip()[:500]
    user_text = typed or "What repair is this? Use the photo."
    # The words the person typed are more specific than the photo, so they win if the two differ.
    classify_text = (f"The person typed this (it wins if the photo shows something else): {typed}"
                     if typed and image_b64 else user_text)
    say("Looking at your photo for the fixture, brand and model clues…" if image_b64
        else "Reading your description…")
    classified = _classify(llm, classify_text, image_b64)
    c = classified.data
    say(f"{classified.model} answered in {classified.latency_ms / 1000:.1f}s")
    telemetry = [_telemetry("classify", classified)]
    base = {
        "what_i_see": str(c.get("what_i_see", "")),
        "fixture_details": str(c.get("fixture_details", "")),
        "confidence": float(c.get("confidence", 0) or 0),
        "telemetry": telemetry,
    }

    if base["what_i_see"]:
        say(f"I see: {base['what_i_see']}")
    if base["fixture_details"]:
        say(f"Clues I found: {base['fixture_details']}")
    say("Safety check: this one needs a pro" if c.get("safety") == "stop" else "Safety check passed")
    if c.get("safety") == "stop":
        return {**base, "status": "stop", "source": "safety",
                "stop_reason": str(c.get("safety_reason") or "This job needs a licensed pro."),
                "stop_hint": STOP_HINT}

    job = get_job(str(c.get("job_id", "")))
    if job:
        plan = {k: job[k] for k in ("id", "name", "difficulty", "time", "tools", "materials",
                                    "goes_wrong", "stop_and_call_pro", "verified")}
        status = "ok" if base["confidence"] >= LOW_CONFIDENCE else "unsure"
        kind = "human-checked" if plan["verified"] else "curated (draft)"
        say(f"Matched a {kind} plan: {plan['name']}")
        return _with_library({**base, "status": status, "source": "curated", "plan": plan}, user_text, say)

    say("Not in my curated list, so I'm writing a plan (AI-generated, double-check it)…")
    generated = llm.json_call(
        GENERATE_SYSTEM,
        f"Job: {base['what_i_see']}\nDetails: {base['fixture_details']}\nUser said: {user_text}",
        image_b64=None,  # the description is enough; saves tokens
        max_tokens=700,
    )
    telemetry.append(_telemetry("generate", generated))
    g = generated.data
    plan = {
        "id": "ai_generated",
        "name": str(g.get("name", "Repair plan")),
        "difficulty": str(g.get("difficulty", "")),
        "time": str(g.get("time", "")),
        "tools": [str(t) for t in g.get("tools", [])][:10],
        "materials": [str(m) for m in g.get("materials", [])][:10],
        "goes_wrong": [
            {k: str(item.get(k, "")) for k in ("problem", "why", "plan_b_tool", "tip")}
            for item in g.get("goes_wrong", [])[:4] if isinstance(item, dict)
        ],
        "stop_and_call_pro": str(g.get("stop_and_call_pro", "")),
        "verified": False,
    }
    return _with_library({**base, "status": "ok", "source": "ai", "plan": plan}, user_text, say)


def _with_library(result: dict, user_text: str, say=lambda _text: None) -> dict:
    """Add the optional Plumbing Plan B Library block. Never changes `plan`, never runs for `stop`,
    and does nothing (the result is returned as is) when the Library is off or has no clear match."""
    if kb.enabled():
        say("Searching the community Library for part-specific tips…")
    block = kb.lookup(user_text, result["what_i_see"], result["fixture_details"])
    if kb.enabled():
        say(f"Found tips for {block['fixtures'][0]['part']}" if block and not block["ambiguous"]
            else "Found parts that might be yours" if block
            else "No part-specific match (add a brand or model to get these)")
    return {**result, "library": block} if block else result

