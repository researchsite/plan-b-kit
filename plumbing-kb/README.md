# plumbing-kb: failure-first DIY plumbing knowledge base

A self-contained sub-project of Plan B Kit. Nothing outside this folder imports from it or depends on it.

For each common plumbing part it records **what usually goes wrong mid-job**, the **point of no return**, and the **cheap Plan B tool** to buy on the same trip. It ships as:

1. **Curated JSON** (`data/`): 10 fixtures + a 36-item tool catalog, validated against a JSON Schema and a safety linter.
2. **A static API + search UI** (`dist/`, deployed to GitHub Pages). Every file is a JSON endpoint agents can fetch.
3. **A demo app** (`app/`): upload a photo, get the matched part, pre-job insurance tools and warnings.
4. **An offline miner** (`scripts/mine_stackexchange.py`) that drafts new failure modes from Stack Exchange DIY dumps for human review.

## Layout
```
schema/fixture.schema.json   Draft-07 schema: fixtures, tools catalog (#/definitions/catalog), mined drafts (#/definitions/candidate)
data/tools_catalog.json      tools, rescue tools, parts: rentable flag + rough avg_cost_usd
data/fixtures/*.json         one file per part family (file name = fixture_id)
data/candidates/             mined drafts (needs_review), never published automatically
scripts/validate_kb.py       schema + tool references + safety linter + CC BY-SA attribution
scripts/build_dist.py        data -> dist/ (also copies site/)
scripts/mine_stackexchange.py, scripts/check_links.py
site/                        index.html (search UI) and llms.txt, copied into dist/
app/main.py                  FastAPI photo-identify demo
tests/test_kb.py             offline tests
dist/                        build output (gitignored)
```

## Run it
```bash
pip install -r plumbing-kb/requirements.txt
python plumbing-kb/scripts/validate_kb.py          # exit 1 on any error
python plumbing-kb/scripts/build_dist.py
python -m http.server 8000 --directory plumbing-kb/dist   # open http://localhost:8000
```
Scripts resolve paths from their own location, so they work from the repo root or from inside `plumbing-kb/`.

Demo app (from `plumbing-kb/`):
```bash
cp app/.env.example app/.env     # optional: add GEMINI_API_KEY or OPENAI_API_KEY
uvicorn app.main:app --reload
```
Without a key it runs in a clearly labelled **DEMO mode**: it matches on the text hint you type and does not analyse the photo.

## API (static JSON, base = your Pages URL)
| Path | What |
|---|---|
| `v1/meta.json` | version and counts |
| `v1/fixtures_index.json` | one row per part, with a lowercase `search_text` |
| `v1/fixtures/<fixture_id>.json` | full fixture: tasks, steps, failure modes, tools by tier, `stop_and_call_pro` |
| `v1/failures.json` | all failure modes flattened, rescue tools resolved |
| `v1/tools_catalog.json` | tool catalog |
| `v1/image_manifest.json` | image URLs, licence, `needs_url_verification` |
| `llms.txt` | short instructions for AI agents |

```bash
curl https://<owner>.github.io/<repo>/v1/fixtures_index.json
```
Tool tiers: `MANDATORY` (you need it), `PRE_JOB_INSURANCE` (cheap Plan B, buy it up front), `CONTINGENCY_ONLY` (only if it goes wrong).

## Adding or changing a fixture
1. Copy an existing file in `data/fixtures/`, set `fixture_id` (same as the file name).
2. Only use `tool_id`s from `tools_catalog.json`; add new tools there first.
3. Do not invent part numbers, prices or brand claims. Leave `part_number_verified: false` until checked with the maker.
4. Every task needs a `PRE_JOB_INSURANCE` tool and a `stop_and_call_pro` list.
5. Run `validate_kb.py`. The safety linter blocks petroleum jelly / Vaseline / WD-40 near rubber seals, flame near PEX/CPVC, and bleach with ammonia or drain cleaner (warnings that say "never" or "do not" are allowed).
6. Images from Stack Exchange or other CC BY-SA sources need `source_url` and `source_author`.

## Honest limits
- All image URLs are **placeholders** (`needs_url_verification: true`) until real, licensed photos are added. The UI shows "photo coming soon".
- Branded part numbers were checked against maker and retailer listings (see TODO.md). Generic fixtures have no part number. Tool prices are rough estimates. The universal pullers are flagged `needs_verification`.
- Steps are general guidance, not professional advice. Gas, electrical panel and structural work: call a licensed pro.
