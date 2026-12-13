# Plan B Kit 🛟

**Every DIY guide assumes the job goes right. Plan B Kit plans for when it doesn't.**

Snap a photo of a home repair (a dripping faucet, a running toilet, a hole in the drywall) and get:

- 🧰 the tools and 🔩 materials
- ⚠️ **what usually goes wrong mid-job**, and the cheap 🛟 **Plan B tool** to buy on the same trip (a cartridge puller for a seized faucet cartridge, golf tees for a stripped hinge screw)
- 🚦 the exact point to **stop and call a pro**, and what to tell them

Works in any phone browser. No app install, no account.

## How it works
```
photo ──► 1 small AI call (open model on Nebius): which job is this? is it safe?
            ├── known job  ──► human-checked Plan B from app/knowledge/jobs.json  (no 2nd call)
            ├── unknown    ──► 2nd AI call, labeled "AI-generated: double-check"
            └── dangerous  ──► 🚦 stop: call a licensed pro
```
Also available as an agent on **Fetch.ai ASI:One**: describe your repair in chat and get the same plan.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # add your keys, or set MOCK_LLM=1
uvicorn app.main:app --reload                            # open http://localhost:8000
pytest -q
```

Fetch.ai agent:
```bash
cd fetch-agent && pip install -r requirements.txt
AGENT_SEED=... PLANB_API_URL=https://your-app.onrender.com AGENT_SHARED_SECRET=... python agent.py
```

## Nebius: open model, verifiable
The core feature (photo → job → plan) runs on an open model served by **Nebius Token Factory**
(`https://api.tokenfactory.nebius.com/v1`). The model comes from `NEBIUS_MODEL_ID`, the key from the
server-only `NEBIUS_API_KEY`; the browser never sees it.

**30-second judge walkthrough**
1. Open the live app, tap the photo button, choose a photo of a faucet or toilet (or type "dripping faucet").
2. Tap **Get my Plan B**. A plan appears with "what goes wrong" and the Plan B tool.
3. Look at the badge under the result: it shows the model name and elapsed milliseconds from that real call.
4. Open `/api/health`: `"simulated": false` and the model id mean live mode.
5. Verify usage independently: Nebius Token Factory console → usage/billing shows the requests and tokens. The app never prints token counts of its own.

With `MOCK_LLM=1` (offline development) the badge reads **SIMULATED (offline mock)** and nothing is sent to Nebius.

## Deploy
`render.yaml` deploys the web app on Render. Set the env vars from `.env.example` in the Render dashboard.

## Safety
General guidance, not professional advice. Gas, electrical wiring and panels, structural work, water heaters and roofs always get "stop and call a licensed pro."

## Built for
Merry Shipmas 2026 (NERDCONF): Fetch.ai "Get your agent hired" + Nebius "Run it on open models".

## License
MIT
