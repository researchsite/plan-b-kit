"""Plan B Kit agent for Fetch.ai Agentverse / ASI:One (the "Get your agent hired" challenge).

It speaks the standard chat protocol, so people can find and talk to it in ASI:One.
It forwards the user's description to the Plan B Kit web API and replies in text.
Photos go through the web app (link in every reply).

Compare with the official starter (github.com/nerdconf/shipmas-starter, fetch-agent/)
and Fetch.ai docs if the uagents API has changed.

Run:  python agent.py   (needs AGENT_SEED, PLANB_API_URL, AGENT_SHARED_SECRET in env)
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from uuid import uuid4

import httpx
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

def _load_dotenv() -> None:
    """Read ../.env (gitignored) so AGENT_SEED etc. don't have to be exported by hand."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

API_URL = os.environ.get("PLANB_API_URL", "http://localhost:8000").rstrip("/")
SECRET = os.environ.get("AGENT_SHARED_SECRET", "")
WEB_URL = os.environ.get("PLANB_WEB_URL", API_URL)
AGENT_SLA_SECONDS = 13  # hard cap on the whole reply; ASI:One gives up at about 15 s
REPLY_TIMEOUT = 12  # HTTP timeout to the planner API, under the cap above

# Python 3.14 no longer creates a main-thread event loop; uagents asks for one while building the Agent.
asyncio.set_event_loop(asyncio.new_event_loop())

agent = Agent(
    name="plan-b-kit",
    seed=os.environ["AGENT_SEED"],  # keep secret; it defines the agent's address
    port=int(os.environ.get("AGENT_PORT", "8001")),
    mailbox=True,
)
chat = Protocol(spec=chat_protocol_spec)

HELP = ("Hi! I'm Plan B Kit. Tell me the home repair you're planning (e.g. 'replace a "
        "dripping kitchen faucet cartridge'). I'll list the tools, the materials, and "
        "what usually goes wrong, plus the Plan B tool to buy on the same trip. "
        f"Want to send a photo instead? Use {WEB_URL}")


def text_reply(text: str, end: bool = True) -> ChatMessage:
    content = [TextContent(type="text", text=text)]
    if end:
        content.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content)


async def ask_planner(description: str, sender: str) -> tuple[str, dict | None]:
    async with httpx.AsyncClient(timeout=REPLY_TIMEOUT) as client:
        response = await client.post(
            f"{API_URL}/api/plan-text",
            json={"description": description[:500]},
            headers={"X-Agent-Secret": SECRET, "X-Sender": sender},
        )
    if response.status_code != 200:
        return "Sorry, I couldn't make a plan right now. Please try again in a minute.", None
    from_api = response.json()
    return format_plan(from_api), from_api


# --- Live lookup: hardware stores near the user (OpenStreetMap Nominatim, no API key) ---
OSM_UA = {"User-Agent": "PlanBKit/0.1 (Merry Shipmas hackathon agent)"}
NOMINATIM = "https://nominatim.openstreetmap.org/search"
AWAITING_PLACE: dict[str, str] = {}  # sender -> the Plan B tool they should shop for


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))


def geocode_attempts(place: str) -> list[dict]:
    """Query variants, most specific first. A bare 5-digit ZIP is tried as a US one before anywhere else."""
    place = " ".join(place.split())
    attempts = []
    if place.isdigit() and len(place) == 5:
        attempts.append({"q": place, "countrycodes": "us"})
    attempts.append({"q": place})
    head = place.split(",")[0].strip()
    if head and head != place:
        attempts.append({"q": head})  # "Seattle, WA, USA" -> "Seattle"
    return attempts


async def find_hardware_stores(place: str, plan_b_tool: str) -> str:
    async with httpx.AsyncClient(timeout=6, headers=OSM_UA) as client:
        hits = []
        for extra in geocode_attempts(place):
            geo = await client.get(NOMINATIM, params={**extra, "format": "json", "limit": 1})
            hits = geo.json()
            if hits:
                break
        if not hits:
            return f"I couldn't find \u201c{place}\u201d. Try a city name or ZIP code."
        lat, lon = float(hits[0]["lat"]), float(hits[0]["lon"])
        d = 0.1  # about 10 km each way
        found = await client.get(NOMINATIM, params={
            "q": "hardware store", "format": "json", "limit": 8, "bounded": 1,
            "viewbox": f"{lon - d},{lat + d},{lon + d},{lat - d}"})
        places = found.json()
    stores = sorted(
        (km_between(lat, lon, float(p["lat"]), float(p["lon"])), p.get("name") or "Hardware store",
         p["lat"], p["lon"]) for p in places)
    if not stores:
        return (f"No hardware stores found near {place}. Try a bigger nearby city, "
                f"or look for \u201c{plan_b_tool}\u201d online.")
    lines = [f"\U0001F4CD **Hardware stores near {place}** (look for: {plan_b_tool})"]
    for dist, name, s_lat, s_lon in stores[:4]:
        link = f"https://www.openstreetmap.org/?mlat={s_lat}&mlon={s_lon}#map=17/{s_lat}/{s_lon}"
        lines.append(f"- {name}, {dist:.1f} km: {link}")
    lines.append("\n\U0001F4A1 Buy the Plan B tool now and return it if you don't need it. "
                 "Call ahead to check stock.")
    return "\n".join(lines)


def format_library(lib: dict) -> str:
    """Text for the API's optional `library` block, with the credits the licence requires."""
    lines = [f"📚 **{lib['label']}**"]
    first = lib["fixtures"][0]
    if lib.get("ambiguous"):
        lines.append("These parts might be yours. Check the model, then read what goes wrong:")
        lines.extend(f"- {f['part']}: {f['url']}" for f in lib["fixtures"])
        return "\n".join(lines)
    note = "" if first.get("part_number_verified") else " (unverified part number, check with the maker)"
    lines.append(f"**{first['part']}**{note}")
    credits = []
    for h in lib["highlights"]:
        lines.append(f"- {h['title']}. Point of no return: {h['point_of_no_return']}")
        credits += [f"{s['source_author']} ({s['source_license']}) {s['source_url']}" for s in h["sources"]]
    lic = lib.get("license") or {}
    if credits:  # CC BY-SA: credit every source behind what we show
        lines.append(f"Credit: {lic.get('required_notice', '')}")
        lines.extend(f"- {c}" for c in dict.fromkeys(credits))
    lines.append(f"Full details: {first['url']}")
    if lic.get("disclaimer"):
        lines.append(f"_{lic['disclaimer']}_")
    return "\n".join(lines)


def format_plan(result: dict) -> str:
    if result.get("status") == "stop":
        hint = f"\n\n💡 {result['stop_hint']}" if result.get("stop_hint") else ""
        return f"🚦 Stop: {result['stop_reason']} Please call a licensed professional.{hint}"
    p = result["plan"]
    lines = ["🛟 **Plan B Kit**", f"**{p['name']}** ({p['difficulty']}, {p['time']})"]
    if result.get("source") == "ai":
        lines.append("_AI-generated plan: double-check before buying._")
    lines.append("\n⚠️ **What usually goes wrong** (buy the Plan B tool on the same trip):")
    for g in p["goes_wrong"]:
        lines.append(f"- {g['problem']}. 🛟 Plan B: {g['plan_b_tool']}. {g['tip']}")
    if result.get("library"):  # optional extra from the API; never on a stop result (returned above)
        lines.append("\n" + format_library(result["library"]))
    lines.append("\n🧰 **Tools:** " + "; ".join(p["tools"]))
    lines.append("🔩 **Materials:** " + "; ".join(p["materials"]))
    lines.append(f"\n🚦 **Stop and call a pro if:** {p['stop_and_call_pro']}")
    lines.append(f"\n📷 Photo check and shopping list: {WEB_URL}")
    return "\n".join(lines)


def chat_text(content) -> str:
    """The user's words only: non-empty text parts. Session start/end frames give an empty string."""
    parts = [c.text.strip() for c in content
             if isinstance(c, TextContent) and isinstance(c.text, str) and c.text.strip()]
    return "\n".join(parts)


JOB_WORDS = {"fix", "replace", "repair", "install", "leak", "leaking", "drip", "dripping", "clog", "clogged",
             "running", "broken", "stuck", "patch", "how", "what", "need", "help", "my", "the"}


def looks_like_place(text: str) -> bool:
    """A short reply like 'Seattle' or '98101', not a new repair question like 'fix a running toilet'."""
    words = text.lower().replace(",", " ").split()
    return 0 < len(words) <= 5 and len(text) <= 40 and not JOB_WORDS & set(words)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = chat_text(msg.content)
    # Debug line: frame types and length only, never the user's words or the sender address.
    ctx.logger.info("Chat message in: frames=%s, text_chars=%d",
                    [getattr(c, "type", type(c).__name__) for c in msg.content], len(text))
    if not text:
        return  # session start/end frames carry no question: acknowledge only, never end the session
    if len(text) < 6 or text.lower() in {"hi", "hello", "help", "hey"}:
        await ctx.send(sender, text_reply(HELP, end=False))  # keep the session open for the real question
        return
    end_session = True
    try:
        if sender in AWAITING_PLACE and looks_like_place(text):
            tool = AWAITING_PLACE.pop(sender)
            reply = await asyncio.wait_for(find_hardware_stores(text, tool),
                                           timeout=AGENT_SLA_SECONDS)
        else:
            AWAITING_PLACE.pop(sender, None)
            reply, result = await asyncio.wait_for(ask_planner(text, sender),
                                                   timeout=AGENT_SLA_SECONDS)
            if result and result.get("status") != "stop" and result.get("plan"):
                tools = [g["plan_b_tool"] for g in result["plan"]["goes_wrong"]]
                AWAITING_PLACE[sender] = ", ".join(tools[:2])
                reply += ("\n\n📍 **Reply with your city or ZIP** and I'll find hardware "
                          "stores near you for the Plan B tool.")
                end_session = False
    except asyncio.TimeoutError:
        ctx.logger.warning("Planner too slow; sent fallback")
        reply = ("That one is taking too long. Please try again in a minute, "
                 f"or use the photo version: {WEB_URL}")
    except (httpx.HTTPError, ValueError, KeyError) as exc:  # never leave the user hanging
        ctx.logger.warning("Lookup failed: %s", type(exc).__name__)
        reply = "Sorry, my workshop is offline for a moment. Please try again shortly."
    await ctx.send(sender, text_reply(reply, end=end_session))
    ctx.logger.info("Reply sent: chars=%d, end_session=%s", len(reply), end_session)


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
