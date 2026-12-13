# plumbing-kb: failure-first DIY plumbing knowledge base

A self-contained sub-project of Plan B Kit. Nothing outside this folder imports from it or depends on it.

For each common plumbing part it records **what usually goes wrong mid-job**, the **point of no return**, and the **cheap Plan B tool** to buy on the same trip. It ships as:

1. **Curated JSON** (`data/`): 15 fixtures + a 50-item tool catalog, validated against a JSON Schema and a safety linter.
2. **A static API + search UI** (`dist/`, deployed to GitHub Pages). Every file is a JSON endpoint agents can fetch.
3. **A demo app** (`app/`): upload a photo, get the matched part, pre-job insurance tools and warnings.
4. **A miner** (`scripts/mine_stackexchange.py`) that drafts failure modes from a Stack Exchange DIY dump or from the public Stack Exchange API, for human review.

## Layout
```
schema/fixture.schema.json   Draft-07 schema: fixtures, tools catalog (#/definitions/catalog), mined drafts (#/definitions/candidate)
data/tools_catalog.json      tools, rescue tools, parts: rentable flag + rough avg_cost_usd
data/fixtures/*.json         one file per part family (file name = fixture_id)
data/candidates/             mined drafts (needs_review), never published automatically
data/license.json            dataset licence, display rules, disclaimer (copied into every served file)
scripts/validate_kb.py       schema + tool references + safety linter + CC BY-SA attribution
scripts/build_dist.py        data -> dist/ (also copies site/)
scripts/mine_stackexchange.py, scripts/check_links.py, scripts/set_image.py, scripts/dev_server.py
site/                        index.html (search UI), help.html and llms.txt, copied into dist/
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

### Check the data by hand in the UI
The page is not baked in: it loads `v1/*.json` when it opens. For editing, use the dev server, which rebuilds on every refresh and shows validation errors in the terminal:
```bash
python plumbing-kb/scripts/dev_server.py        # open http://localhost:8000
```
In the page:
- **Quick filters** (dashed chips, with counts): *Needs checking*, *Community-sourced*, *Likely to go wrong*, *Stuck or seized*, *Leaks*, *Under 45 min*, *Plan B kit under $20*, *No real photo yet*, *Unverified part number*. They combine with the category chips and the search box.
- Cards show flags: photo pending, tools to verify, how many failures are community-sourced.
- Open a part: the top **Review checklist** shows ticks and crosses for part number checked, real photos, tools flagged for fit, a point of no return on every failure, a Plan B tool and a stop-and-call-a-pro list on every task, and community sources. Each failure lists "Learned from" links to open and compare with the original post.
- "Raw JSON for this part" opens the file served to agents.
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
| `v1/attribution.json` | community sources: author, licence, which parts use them |
| `llms.txt` | short instructions for AI agents |

```bash
curl https://<owner>.github.io/<repo>/v1/fixtures_index.json
```
Tool tiers: `MANDATORY` (you need it), `PRE_JOB_INSURANCE` (cheap Plan B, buy it up front), `CONTINGENCY_ONLY` (only if it goes wrong).

## Photos: external links with credit
Photos are **linked, not copied**: `images[].url` is the external address, next to `source_license`, `source_author` and `source_url`. To add one:
```bash
python plumbing-kb/scripts/set_image.py moen_positemp_1222 OEM_CLEAN \
  --url https://upload.wikimedia.org/.../photo.jpg --license "CC BY-SA 4.0" \
  --author "Jane Doe" --source-url https://commons.wikimedia.org/wiki/File:Photo.jpg
```
It checks that the URL really serves an image, clears the placeholder flag, validates, and undoes the change if validation fails. Rules enforced by `validate_kb.py`: a real image cannot use the `PLACEHOLDER` licence or an `example.com` URL; CC BY and CC BY-SA need author and source URL; Manufacturer-Permitted needs a source URL. The UI shows real photos with a credit line and falls back to "photo unavailable" if the host stops serving them. If a host blocks hotlinking, host a copy you have the right to use instead.

### Community photos already in use
13 photos come from DIY Stack Exchange posts (user-uploaded, CC BY-SA, same terms as the post text). Each is credited to the **uploader** (the question's author), links the post, and was looked at before use. One candidate was rejected because it was a magazine's stock diagram pasted into a post, not the poster's own image: always check an image is the poster's own before using it. Brand-new ("OEM clean") photos are still placeholders because forum posts rarely show new parts.

## Help for first-time DIYers
`site/help.html` (served at `/help.html`) explains every button, filter, chart, card, label and checklist item in plain language, with a safe first-time routine and a word list. The main page links to it. Quick-filter buttons also have tooltips.

## Licence is part of the API
`v1/license.json` carries the dataset licence (CC BY-SA 4.0), the display rules for apps (`attribution_rules`), the disclaimer and licence URLs. Every served fixture has a `license` block (notice, disclaimer, the sources to credit), index rows and failure rows have `requires_attribution`, and images have `requires_attribution` and `display_ok`. `meta.json` summarises it. A calling app must show the credits; see `INTEGRATION.md` section 4.

## Using it from the main app
See [INTEGRATION.md](INTEGRATION.md): endpoints, the licence rules, and the exact changes to make in the main project.

## Tools are brand-neutral
A tool entry names what it does, not a brand (`cartridge_puller`, not a Moen or Delta part). `compatible_with` lists what it is known to fit, and `notes` say to check the listing names your valve series. Another brand that fits works just as well.

## Where the failure modes come from
Ten seed fixtures were written from general knowledge and then checked against maker listings. Five fixtures and many extra failure modes were learned from accepted answers on DIY Stack Exchange, fetched with `mine_stackexchange.py --api`. They are **paraphrased, never copied**, and each failure mode has a `sources` entry (title, URL, author, licence). `v1/attribution.json` lists every source once.

## Licence of the data
Failure-mode text derived from Stack Exchange is CC BY-SA 3.0 or 4.0. Reuse the data under **CC BY-SA 4.0 with the attribution in `attribution.json`**.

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
