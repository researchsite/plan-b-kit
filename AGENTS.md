# AGENTS.md: instructions for AI coding agents

Read this before changing anything. It applies to Claude Code, Codex, Cursor and any other agent.

## What this project is
**Plan B Kit**: a person photographs a home DIY job (e.g. an old faucet). They get the tools and materials, plus **what usually goes wrong mid-job and the cheap "Plan B" tool that rescues it** (e.g. a cartridge puller for a seized cartridge), plus a clear "stop and call a pro" line.

The Plan B part is the product. Everything else is table stakes.

Built for the Merry Shipmas hackathon (Dec 12–19, 2026). Main challenge: **Fetch.ai "Get your agent hired"**. Power-up: **Nebius "Run it on open models"**.

## Layout
```
app/main.py            FastAPI app: /, /api/analyze, /api/plan-text, /api/feedback, /api/health, /api/jobs
app/planner.py         classify (1 AI call) -> curated plan, or a 2nd AI call for unknown jobs
app/knowledge/jobs.json  curated, human-checked Plan B knowledge (THE moat)
app/kb.py              optional supplement from the Plumbing Plan B Library (off unless PLUMBING_KB_URL is set)
plumbing-kb/           separate plumbing knowledge base (static JSON API)
app/llm.py             OpenAI-compatible client (Nebius), MockLLM for offline dev
app/tracking.py        HMAC-hashed user reporting to Merry Shipmas
static/                index.html, app.js (plain JS, no build), style.css
fetch-agent/agent.py   uAgents chat-protocol agent for ASI:One; calls /api/plan-text
tests/                 pytest, runs offline with MOCK_LLM=1
skills/                task playbooks for agents (see below)
_private/              owner's private notes. NEVER read into commits, NEVER commit, NEVER quote secrets from it
```

## Commands
```bash
pip install -r requirements.txt
MOCK_LLM=1 uvicorn app.main:app --reload   # run without an API key
pytest -q                                   # must pass before every commit
```

## Rules
1. **Cost discipline.** Known jobs use ONE small classify call and no second call. Don't add AI calls to the hot path without a reason written in the PR. Keep `max_tokens` tight. Photos are shrunk to 1024 px in the browser. Keep it that way.
2. **Safety first.** Gas, electrical panels or wiring, structural work, water heaters, roofs, asbestos: the classifier must return `safety: "stop"`. Never weaken the safety rule in `CLASSIFY_SYSTEM`. Every plan must include `stop_and_call_pro`.
3. **Curated beats generated.** New common jobs go into `jobs.json` (use `skills/add-diy-job`). AI-generated plans must stay labeled "AI-generated: double-check".
4. **No invented facts.** Don't invent part numbers, prices or brand-specific claims in curated data. If unsure, leave it out.
5. **Secrets.** Keys live in `.env` (gitignored) and in the host's env settings. Never log `NEBIUS_API_KEY`, `MS_INGEST_KEY`, `AGENT_SEED` or `AGENT_SHARED_SECRET`. Never send raw phone numbers or agent addresses anywhere except hashed via `app/tracking.py`.
6. **Safe rendering.** In `static/app.js`, insert server text with `textContent` only, never `innerHTML`.
7. **Small, shippable changes.** The hackathon scores progress across shipped versions. Every user-visible change gets a line in `CHANGELOG.md` (use `skills/ship-version`).
8. **Tests.** Add or adjust a test in `tests/` for any planner, API or knowledge change. Tests must run offline.
9. **Plain language.** UI text is for people who have never held a pipe wrench. No jargon without an explanation.

## Skills (playbooks)
- `skills/add-diy-job/SKILL.md`: add or verify a job in the knowledge base
- `skills/ship-version/SKILL.md`: release a version tied to user/peer feedback (changelog, deploy, announce)
- `skills/linkedin-post/SKILL.md`: write the LinkedIn post in the owner's style

For Claude Code, these are also discoverable if you copy or symlink `skills/*` into `.claude/skills/`.
