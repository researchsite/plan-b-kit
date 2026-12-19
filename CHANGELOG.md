# Changelog

Every version lists the feedback that drove it (Merry Shipmas scores progress across shipped versions).

## Unreleased
- A tip under the description box now asks for the brand and model (with where to find them), because the right cartridge depends on it (16 languages). **Feedback behind it:** a tester said "ask brand/model upfront with a photo example, since the cartridge choice depends on it"
- After you get an answer the photo is cleared automatically, so the next description is never sent with the old photo. **Feedback behind it:** found by the builder while testing "gas line" after a faucet photo
- A photo the AI can't read no longer leaves you stuck on "Looking at your photo…". If you also typed a description, it is used automatically ("I couldn't read that photo, so I'm using your description only"); if not, you get a clear message to try another photo or describe the job
- Bug fix: after a photo was added, typing a new description still got the old photo's answer. There is now a "Remove photo" button (16 languages), and when you give both a photo and words, your words win. **Feedback behind it:** found by the builder while using it
- First request after the free host has been asleep: after 6 seconds the page now says "Waking up the server, this can take up to 30 seconds" (in all 16 languages) instead of looking stuck. The Nebius model ID (`google/gemma-3-27b-it`) is now written in `.env.example` and the README
- Honesty fix: the progress steps no longer say "human-checked" for plans that are still drafts (they say "curated (draft)"); the faucet plan lost one unsourced detail ("wait 10 minutes")
- The page now speaks 16 languages (English, Spanish, French, German, Portuguese, Italian, Dutch, Polish, Turkish, Hindi, Arabic, Chinese, Japanese, Korean, Russian, Indonesian), picked from your browser or the menu. Repair plans stay in English for now and the page says so. **Feedback behind it:** two testers wrote in Spanish
- New answer design: a briefing with the job at a glance, a "pack your rescues" bar with one segment per Plan B tool, numbered snag cards, tick-off lists for tools and materials, and a progress timeline that shows how long each step took. **Feedback behind it:** "the design is good but could be improved"
- Stop screens (web and chat) now say what to do next: if you meant something safer, like only an air filter, say which part. The stop rule itself is unchanged. The chat agent also finds US ZIP codes and "City, State" replies when looking for hardware stores
- Live "what I'm doing" steps while a plan is made (sending, reading the photo, safety check, matching a plan, searching the Library); the scan animation only runs for photos. "Know your part?" is now a pop-up so the page doesn't grow, and the app says when part-specific tips came from your photo, your text or the part you picked, or why none were found
- Optional "Extra from the Plumbing Plan B Library": when you name a known plumbing part (like a Moen 1222 cartridge), the plan gets an extra card with part-specific "point of no return" warnings, rescue steps and full credits to the community answers behind them. Off unless configured; never changes the plan, never shown on Stop. The chat agent shows the same block. Added `/api/library/status`
- Chat agent can add an optional "Extra from the Plumbing Plan B Library" block (failure points of no return for recognised plumbing parts). It only adds to the plan, is off unless `PLUMBING_KB_URL` is set, and is skipped on any error or safety stop
- New `plumbing-kb/`: separate plumbing knowledge base (10 checked parts, static JSON API for GitHub Pages, search page, photo demo, Stack Exchange miner)

## v0.1.1 — 2026-12-12 — Real Nebius model, workshop look
**Feedback behind it:** builder's own first test: plain look felt generic, and the AI timeout was too long.
- Runs on a real open model on Nebius (Gemma 3 27B); model + latency badge shows live values
- Model call capped at 14 s; Fetch.ai agent replies within 13 s or sends a friendly fallback
- Offline mock runs are labeled "SIMULATED"; tests cover garbled model output; README has a 30-second Nebius judge walkthrough
- "Snag" cards: every thing that can go wrong has a health bar and a highlighted Plan B tool; tap "I'll bring this" and a progress bar shows how many snags are covered. Scan animation while the photo is read. Stop screen stays plain and serious
- Earlier look (superseded): workshop-pegboard: hazard-tape Stop card, Plan B tool highlighted, cards slide in, fades in from dark (motion off for reduced-motion users)

## v0.1 — 2026-12-12 — First working version
**Starting point:** new project, started at the Merry Shipmas kickoff. Scaffold generated with AI assistance on Dec 12.
- Photo or description → job identified → tools, materials, "what usually goes wrong" with Plan B tools, and stop-and-call-a-pro line
- 10 curated jobs (draft, to be human-verified)
- Safety stop for gas, wiring, structural, water heater, roof jobs
- Fetch.ai chat agent for ASI:One
- Model badge (model ID + latency) for the Nebius power-up
