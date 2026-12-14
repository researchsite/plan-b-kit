# Plan B Kit: architecture

A person describes (or photographs) a home DIY job. Plan B Kit returns the tools and materials, **what usually goes wrong mid-job and the cheap "Plan B" tool that rescues it**, and a clear "stop and call a pro" line.

## Diagram

```mermaid
flowchart TB
    subgraph Users["1. People"]
        U1["Web visitor<br/>photo and/or text"]
        U2["ASI:One chat user<br/>text only"]
    end

    subgraph Fetch["2. Fetch.ai network"]
        ASI["ASI:One<br/>finds the agent, sends chat"]
        AV["Agentverse mailbox<br/>post office, runs no code"]
    end

    subgraph Render["3. Render container (one process tree, started by start.py)"]
        direction TB
        AG["fetch-agent/agent.py<br/>uAgents chat protocol<br/>polls the mailbox"]
        subgraph API["FastAPI app (app/main.py)"]
            EP["/api/analyze, /api/analyze/stream<br/>/api/plan-text, /api/health<br/>/api/library/*"]
            PL["planner.py<br/>classify, then curated plan<br/>or AI plan"]
            KBL["kb.py<br/>optional Library supplement"]
            TR["tracking.py<br/>HMAC-hashed user report"]
        end
        UI["static/<br/>index.html, app.js, style.css"]
        JOBS[("knowledge/jobs.json<br/>10 curated jobs (drafts, being verified)")]
    end

    subgraph External["4. External services"]
        NEB["Nebius Token Factory<br/>google/gemma-3-27b-it"]
        LIB[("Plumbing Plan B Library<br/>static JSON on GitHub Pages")]
        OSM["OpenStreetMap Nominatim<br/>hardware-store lookup"]
        MS["Merry Shipmas<br/>user counting"]
    end

    CHK["Checkly<br/>pings /api/health to keep Render awake"]

    U1 --> UI --> EP
    U2 --> ASI --> AV
    AG <-->|"outbound polling"| AV
    AG -->|"POST /api/plan-text<br/>X-Agent-Secret"| EP
    AG -->|"city reply"| OSM
    EP --> PL
    PL --> JOBS
    PL -->|"1 classify call<br/>(+1 only for unknown jobs)"| NEB
    PL --> KBL --> LIB
    EP --> TR --> MS
    CHK --> EP
```

## Layers

### 1. People
- **Web visitors** use the page in `static/`. They can upload a photo (shrunk to 1024 px in the browser), type a description, or both.
- **ASI:One users** chat with the agent in text. For photos, the agent's reply links to the web app.

### 2. Fetch.ai network
- **ASI:One** is the search and chat front door. It discovers the agent through the Agentverse search index (indexing takes hours).
- **Agentverse mailbox** is a post office. It holds messages for the agent and runs none of our code. Our agent has no public address, so it polls the mailbox outward. That is why it works behind Render.

### 3. Render container
`start.py` is the launcher. It starts the web app, and, only when `AGENT_SEED` is set, a supervised agent subprocess that restarts 10 s after any crash. It publishes the agent's state in `/api/health` as `agent_state`.

- **Agent (`fetch-agent/agent.py`)** speaks the uAgents chat protocol.
  - It acknowledges every message at once, ignores empty session frames, and caps the whole reply at 13 s (ASI:One gives up at about 15 s).
  - It asks the web API for the plan, then asks for the user's city and finds hardware stores.
  - It shares no code path with the web UI except HTTP to `/api/plan-text`, authenticated with a shared secret.
- **FastAPI app (`app/main.py`)** exposes the endpoints.
  - `/api/analyze/stream` streams real progress steps (NDJSON) to the page, so users see what is happening.
  - `/api/plan-text` serves the agent.
  - `/api/health` reports status.
  - There is a daily per-IP limit.
- **Planner (`app/planner.py`)** is the brain, and it is built for low cost.
  1. One small AI call classifies the job and decides safety.
  2. If it matches a curated job, no second call is made.
  3. If it is unknown, a second AI call writes a plan labeled "AI-generated: double-check".
  - Gas, electrical, structural, water heaters, roofs and asbestos return `safety: "stop"`. Every plan has `stop_and_call_pro`.
- **Knowledge (`app/knowledge/jobs.json`)** holds the curated plans. They are labeled "Draft list" until a person verifies each one against manufacturer or trusted repair guides (`verified: true`). Curated plans beat generated ones, which is the main advantage.
- **Library supplement (`app/kb.py`)** adds community data from the Plumbing Plan B Library as an extra card. It is off unless `PLUMBING_KB_URL` is set. It never runs on a "stop" result, never changes the plan, adds no AI calls, and always shows the licence credits (CC BY-SA 4.0).
- **Tracking (`app/tracking.py`)** reports a user to Merry Shipmas. Phone numbers and agent addresses are sent only as HMAC hashes.
- **Frontend (`static/`)** is plain JS and CSS with no build step. Server text is inserted with `textContent` only, never `innerHTML`.

### 4. External services
| Service | Used for | Cost / risk |
|---|---|---|
| Nebius Token Factory | The language model (classify and unknown-job plans), through an OpenAI-compatible client with a 14 s timeout | Pay per call, key stays server-side |
| Plumbing Plan B Library | Extra community knowledge, read-only JSON | Free, falls back silently when down (60 s pause) |
| OpenStreetMap Nominatim | Geocode a city and find hardware stores | Free, no key, light use only |
| Merry Shipmas | Counts real users | Hashed IDs only |
| Checkly | Pings `/api/health` so the free Render instance does not sleep | Must stay at 10 min or less |

## One request, end to end (ASI:One)
1. The user types a repair question in ASI:One.
2. ASI:One delivers it to the Agentverse mailbox.
3. The agent (polling) picks it up and sends an acknowledgement.
4. The agent calls `POST /api/plan-text` inside the same container.
5. The planner classifies (Nebius) and returns the curated plan, plus the optional Library card.
6. The agent formats the text, adds "reply with your city or ZIP", and sends it back through the mailbox.
7. The user replies with a city. The agent queries Nominatim and returns nearby hardware stores.

## Rules that shape the design
- **Cost:** known jobs use one small AI call. Do not add AI calls to the hot path.
- **Safety:** the `CLASSIFY_SYSTEM` stop rule is never weakened.
- **Secrets:** `NEBIUS_API_KEY`, `MS_INGEST_KEY`, `AGENT_SEED` and `AGENT_SHARED_SECRET` live only in `.env` and Render's environment. They are never logged.
- **Offline tests:** `MOCK_LLM=1` uses a simulated model, labeled SIMULATED in the UI. `pytest -q` needs no network.

## Hosting notes
- Render's free plan sleeps after 15 minutes without inbound web traffic. The agent's outbound polling does not count, so keep Checkly pinging.
- Render's default Python is 3.14. `agent.py` creates an event loop before building the Agent, because uagents needs one.
- Render settings: Build Command `pip install -r requirements.txt -r fetch-agent/requirements.txt`, Start Command `python start.py`.
