"""One process for hosting: the web app, plus the Fetch.ai agent when AGENT_SEED is set.

On a paid always-on Render service this keeps the agent online without a second service.
The agent starts only if AGENT_SEED is set in the host's environment, so nothing changes
until you add it. If the agent crashes it is restarted; the web app is not affected.
Never print the seed or any key here.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESTART_SECONDS = 10


def agent_env(port: str, base: dict[str, str]) -> dict[str, str]:
    """Environment for the agent: it talks to the web app in this same container."""
    env = dict(base)
    env["PLANB_API_URL"] = f"http://127.0.0.1:{port}"
    if not env.get("PLANB_WEB_URL") and env.get("RENDER_EXTERNAL_URL"):
        env["PLANB_WEB_URL"] = env["RENDER_EXTERNAL_URL"]  # link shown to chat users
    return env


def set_state(state: str) -> None:
    """Shown in /api/health as agent_state so the host can be checked from outside."""
    os.environ["PLANB_AGENT_STATE"] = state


def supervise_agent(env: dict[str, str]) -> None:
    while True:
        set_state("running")
        result = subprocess.run([sys.executable, str(ROOT / "fetch-agent" / "agent.py")],
                                env=env, cwd=ROOT / "fetch-agent")
        set_state(f"restarting (last exit code {result.returncode})")
        print(f"[start] agent exited with code {result.returncode}; restarting in {RESTART_SECONDS}s", flush=True)
        time.sleep(RESTART_SECONDS)


def main() -> None:
    port = os.environ.get("PORT", "8000")
    if os.environ.get("AGENT_SEED"):
        print("[start] AGENT_SEED is set: starting the Fetch.ai agent", flush=True)
        threading.Thread(target=supervise_agent, args=(agent_env(port, dict(os.environ)),), daemon=True).start()
    else:
        set_state("off: AGENT_SEED not set")
        print("[start] AGENT_SEED not set: web app only", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=int(port))


if __name__ == "__main__":
    main()
