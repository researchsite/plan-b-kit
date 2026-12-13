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


async def ask_planner(description: str, sender: str) -> str:
    async with httpx.AsyncClient(timeout=REPLY_TIMEOUT) as client:
        response = await client.post(
            f"{API_URL}/api/plan-text",
            json={"description": description[:500]},
            headers={"X-Agent-Secret": SECRET, "X-Sender": sender},
        )
    if response.status_code != 200:
        return "Sorry, I couldn't make a plan right now. Please try again in a minute."
    from_api = response.json()
    return format_plan(from_api)


def format_plan(result: dict) -> str:
    if result.get("status") == "stop":
        return f"🚦 Stop: {result['stop_reason']} Please call a licensed professional."
    p = result["plan"]
    lines = ["🛟 **Plan B Kit**", f"**{p['name']}** ({p['difficulty']}, {p['time']})"]
    if result.get("source") == "ai":
        lines.append("_AI-generated plan: double-check before buying._")
    lines.append("\n⚠️ **What usually goes wrong** (buy the Plan B tool on the same trip):")
    for g in p["goes_wrong"]:
        lines.append(f"- {g['problem']}. 🛟 Plan B: {g['plan_b_tool']}. {g['tip']}")
    lines.append("\n🧰 **Tools:** " + "; ".join(p["tools"]))
    lines.append("🔩 **Materials:** " + "; ".join(p["materials"]))
    lines.append(f"\n🚦 **Stop and call a pro if:** {p['stop_and_call_pro']}")
    lines.append(f"\n📷 Photo check and shopping list: {WEB_URL}")
    return "\n".join(lines)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if len(text) < 6 or text.lower() in {"hi", "hello", "help", "hey"}:
        await ctx.send(sender, text_reply(HELP))
        return
    try:
        reply = await asyncio.wait_for(ask_planner(text, sender), timeout=AGENT_SLA_SECONDS)
    except asyncio.TimeoutError:
        ctx.logger.warning("Planner too slow; sent fallback")
        reply = ("That one is taking too long. Please try again in a minute, "
                 f"or use the photo version: {WEB_URL}")
    except httpx.HTTPError:
        ctx.logger.warning("Planner API unreachable")
        reply = "Sorry, my workshop is offline for a moment. Please try again shortly."
    await ctx.send(sender, text_reply(reply))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
