---
name: add-diy-job
description: Add a new home repair job to the Plan B Kit knowledge base (app/knowledge/jobs.json), or verify an existing draft entry. Use when users keep asking about a job that isn't curated yet, or before flipping verified to true.
---

# Add or verify a DIY job

The curated knowledge base is the moat. A wrong Plan B tool costs someone a wasted trip or a broken fixture, so accuracy beats coverage.

## Pick what to add
1. Check feedback and logs for jobs that came back `source: "ai"` most often. Those are the next candidates.
2. Prefer common, beginner-safe jobs. Never add gas, electrical wiring or panels, structural, roofing or water-heater jobs. Those must stay "stop".

## Write the entry
Add an object to `jobs` in `app/knowledge/jobs.json` with every field:

| Field | Rule |
|---|---|
| `id` | snake_case, unique |
| `name` | Plain English task, e.g. "Replace a showerhead" |
| `keywords` | 4–8 words people actually say ("dripping faucet", not "cartridge valve assembly") |
| `difficulty` | easy, easy-medium, medium or hard |
| `time` | Honest range, e.g. "45-90 min" |
| `verified` | `false` until step "Verify" is done |
| `tools` / `materials` | Short items. Explain jargon in parentheses |
| `goes_wrong` | **2–3 items**, each with `problem`, `why`, `plan_b_tool`, `tip`. These are the mid-job failures a first-timer hits. The Plan B tool should be cheap and buyable on the first store trip |
| `stop_and_call_pro` | The exact point to stop, and what to tell the pro |

Keep every string under ~25 words. No part numbers or prices unless verified.

## Verify (before setting `verified: true`)
1. Check each `goes_wrong` item against at least one trusted source: manufacturer instructions, a major retailer's how-to guide, or a licensed tradesperson.
2. Confirm the Plan B tool really exists under that name in a hardware store.
3. Confirm the stop line is conservative.
4. Note the source in the commit message.

## Finish
- Run `pytest -q`. `test_knowledge_base_is_valid` checks the schema.
- Add a line to `CHANGELOG.md` under Unreleased: "Added Plan B for <job>".
