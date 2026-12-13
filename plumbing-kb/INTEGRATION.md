# Integrating the Plumbing Plan B Library into Plan B Kit

A task brief for a coding session. Everything needed is in this file. Read it fully, then read `AGENTS.md` in the repo root. It wins on any conflict about cost, safety, secrets, rendering and tests.

## 0. Goal in one paragraph
The Library (`plumbing-kb/`) is a static JSON API on GitHub Pages: for plumbing parts it lists what goes wrong, the point of no return, the cheap Plan B tools and a stop-and-call-a-pro list. Plan B Kit's own plan stays the source of truth. The Library is an **optional supplement**: when the user's job clearly matches a known part, add a labelled "Extra from the Plumbing Plan B Library" block. If the Library is off, unreachable, or nothing matches clearly, the response must be exactly what it is today.

## 1. Non-negotiables
1. **Supplement, never source.** Never replace or reorder `plan`. Never block the reply on the Library. Any failure returns "no library data" silently (log the error type only).
2. **No new AI calls** (AGENTS.md rule 1). Matching is plain code.
3. **Licence is mandatory** (section 4). If you show text that came from a failure mode with `sources`, you must show the credit.
4. **Safety** (rule 2): if `status == "stop"`, never attach library data. Keep every plan's `stop_and_call_pro` and never shorten the Library's disclaimer.
5. **Safe rendering** (rule 6): in `static/app.js` use `textContent` only. Set an `href` only if it starts with `https://`.
6. **Off by default.** Nothing happens unless `PLUMBING_KB_URL` is set.
7. **No secrets.** The Library is public and needs no key. Do not log user text with it.
8. **Tests offline** (rule 8). Never hit the network in tests.
9. **Changelog** (rule 7): add a line under "Unreleased" in `CHANGELOG.md`.

## 2. The Library API
Base URL = `PLUMBING_KB_URL` with no trailing slash, e.g. `https://researchsite.github.io/plan-b-kit`. Everything is a static file: GET only, no auth, CORS open. Pin to `v1`. Ignore unknown fields. Fetch with a 3 s timeout and cache in memory for 1 hour (`CACHE_SECONDS`).

| Path | Use it for | Notes |
|---|---|---|
| `/v1/meta.json` | version, counts, **licence summary** | `api_version`, `catalog_version`, `counts`, `license{name,url,required_notice,details}` |
| `/v1/fixtures_index.json` | **matching** a job to a part | array of rows, below |
| `/v1/fixtures/<fixture_id>.json` | **full part** to display | includes a `license` block, below |
| `/v1/failures.json` | all failure modes flat (search by problem) | each row has `fixture_id`, `title`, `point_of_no_return_warning`, `contingency_steps`, `rescue_tools[]`, `sources[]`, `requires_attribution` |
| `/v1/tools_catalog.json` | tool names, rough prices, `rentable`, `needs_verification`, `compatible_with` | tools are brand-neutral |
| `/v1/image_manifest.json` | photos with licence, `requires_attribution`, `display_ok` | do not show images with `display_ok: false` |
| `/v1/attribution.json` | every community source once, with `used_in` fixtures | for a credits page |
| `/v1/license.json` | **dataset licence, display rules, disclaimer, licence URLs** | machine-readable rules |
| `/llms.txt`, `/help.html`, `/#<fixture_id>` | for agents, for people, deep link to a part in the UI | |

### 2.1 `fixtures_index.json` row (fields you need)
`fixture_id`, `brand`, `model_series`, `oem_part_number`, `part_number_verified`, `category`, `visual_identifiers[]`, `task_names[]`, `estimated_minutes`, `failure_count`, `high_likelihood_failures`, `failure_titles[]`, `insurance_tool_ids[]`, `insurance_tool_names[]`, `insurance_cost_usd`, `unverified_tools[]`, `has_real_photos`, `sourced_failures`, `requires_attribution`, `license`, `thumbnail{...}`, `detail_url`, `search_text` (lowercase blob).

### 2.2 `fixtures/<id>.json` (fields you need)
`fixture_id`, `brand`, `model_series`, `oem_part_number`, `part_number_verified`, `tasks[]` each with `task_name`, `estimated_minutes`, `happy_path_steps[]`, `failure_modes[]`, `tools[]` (`tool_id`, `tier` in `MANDATORY | PRE_JOB_INSURANCE | CONTINGENCY_ONLY`, `why`), `stop_and_call_pro[]`.
A failure mode: `failure_id`, `title`, `description`, `likelihood` (`low|medium|high`), `warning_signs[]`, `point_of_no_return_warning`, `contingency_steps[]`, `rescue_tool_ids[]`, `sources[]` (optional: `source_title`, `source_url`, `source_author`, `source_license`, `license_url`).
Added by the build, **display these**:
```json
"license": {
  "dataset_license": "CC BY-SA 4.0", "dataset_license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
  "requires_attribution": true,
  "required_notice": "Plumbing Plan B Library. Some failure notes are paraphrased from community answers on DIY Stack Exchange (CC BY-SA 3.0 or 4.0). Keep the credit shown with each note.",
  "disclaimer": "General guidance, not professional advice. ...",
  "sources": [ { "source_title": "...", "source_url": "https://...", "source_author": "...", "source_license": "CC BY-SA 4.0", "license_url": "https://..." } ],
  "details": "../license.json"
}
```

## 3. Matching a job to a part
A working reference is `fetch-agent/kb_supplement.py` (`match_fixtures`). Reuse its rules, do not invent looser ones:
- Match only on **brand, model name or part number** (tokens of `brand`, `model_series`, `oem_part_number`, `fixture_id`), or, for generic parts, **two or more distinctive words** from the part name (for example "wax" and "ring").
- Ignore generic words (shower, valve, cartridge, faucet, toilet, sink, kitchen, series, handle and so on).
- Several parts tie (for example "moen shower cartridge" fits two Moen parts): show **links only**, no specifics.
- Vague text ("fix a dripping faucet") matches nothing, and that is correct.
- Match against: the user's text + `what_i_see` + `fixture_details` from the classify step (already computed, no extra AI call).

## 4. Licence and attribution (the API carries it; the app must show it)
Data: **CC BY-SA 4.0** (sources are CC BY-SA 3.0 and 4.0; each failure keeps its own source licence). Not legal advice. The exact rules are in `/v1/license.json` under `attribution_rules`. In short:
1. If a failure mode you show has `sources`, show for each: **title as a link to `source_url`, `source_author`, `source_license`**.
2. If the part has `license.requires_attribution`, show `license.required_notice` on the same screen or message.
3. Share-alike: do not publish derived datasets or text without CC BY-SA and the credits.
4. Images: show only if `display_ok` is true. If `requires_attribution`, show `source_license`, `source_author` and a link to `source_url` next to the image.
5. Always show the library `disclaimer`, and the part's `stop_and_call_pro` list.
Add a credits link (`/v1/attribution.json` or the Library's page) to the web app footer when the feature is on.

## 5. Changes needed in this repo
### 5.1 Config
- `.env.example`: `PLUMBING_KB_URL=` already exists. Add `PLUMBING_KB_TIMEOUT_SECONDS=` (default 3) and `PLUMBING_KB_CACHE_SECONDS=` (default 3600).
- `app/config.py`: add `kb_url`, `kb_timeout`, `kb_cache_seconds` to `Settings`, read in `get_settings()`.
- `render.yaml`: add `PLUMBING_KB_URL` with `sync: false`.

### 5.2 New module `app/kb.py`
Public API (sync, never raises):
```python
def lookup(user_text: str, what_i_see: str = "", fixture_details: str = "") -> dict | None:
    """Return the `library` block (section 6) or None."""
```
- `httpx` is already a dependency. Use a module-level cache `{index, fetched_at}` and a small per-fixture cache.
- Fetch `fixtures_index.json`, match (section 3), fetch the chosen fixture, build the block. Return `None` if disabled, on any `httpx.HTTPError`, `ValueError`, `KeyError`, `TypeError`, or when nothing matches.
- Pick up to 2 failure modes to highlight: `likelihood == "high"` first. Map `rescue_tool_ids` to names using `tools_catalog.json` (fetch and cache it with the index) or use the fixture's `insurance` info. Skip rescue names if the catalog is unavailable.
- Copy the matching helpers from `fetch-agent/kb_supplement.py` (the agent is a separate process, so a small copy is fine). Keep the behaviour identical and cover it with the same tests.

### 5.3 `app/planner.py`
At the end of `build_plan`, for `status` in `ok | unsure` only (never `stop`): `library = kb.lookup(user_text, base["what_i_see"], base["fixture_details"])`. If it is not `None`, add `"library": library` to the returned dict. No other change to the result, no new AI call, no change to telemetry.

### 5.4 `app/main.py`
- `/api/analyze` and `/api/plan-text`: no signature change. They now carry `library` when present.
- `/api/health`: add `"library": {"enabled": bool, "base_url_host": "<host only>"}`. Do not return the full URL if it could include credentials.
- New `GET /api/library/status`: `{"enabled": bool, "ok": bool, "api_version": ..., "counts": {...}, "license": {...}}` from `meta.json`, for judges and for debugging. Cached, 3 s timeout, returns `{"enabled": false}` when off.

### 5.5 Web UI (`static/index.html`, `static/app.js`, `static/style.css`)
When `data.library` exists, render a card **below** the plan card:
- Heading: `library.label`.
- Part line: `library.fixtures[0].part` (+ "unverified part number, check with the maker" if `part_number_verified` is false).
- Each highlight: title, "Point of no return: …" in the existing red style, numbered Plan B steps, rescue tool names.
- Credits for every shown source (section 4 rule 1), the `required_notice` and `disclaimer` in small text, and a link "See the full part" to `library.fixtures[0].url`.
- If there are several `fixtures` (ambiguous), show links only.
- Use the existing `el()` helper and `textContent`. Create `a` elements with `href` set only when it starts with `https://`, `target="_blank"`, `rel="noopener noreferrer"`.
- Add a footer link to the Library credits when `/api/health` says the library is enabled.

### 5.6 Fetch.ai agent (`fetch-agent/`)
Two options. **Preferred:** use the API's `library` field, so there is one matcher and one source of truth.
- `format_plan(result)`: after the "What usually goes wrong" part, append a block built from `result["library"]` (same wording as `format_supplement`: label, part, up to 2 failures with point of no return, a `Credit:` line with each source as `author (licence) url`, the notice, and the part link).
- Remove the parallel `kb_supplement` call and delete `fetch-agent/kb_supplement.py` and `tests/test_kb_supplement.py`, or leave them in place unused until the API change is deployed (then remove).
- Keep the 13 s SLA and the stop-result rule (no supplement on stop).
Until the API field exists, the current `kb_supplement.py` path already works and already prints credits.

### 5.7 Tests (offline, add to `tests/`)
- `tests/test_kb.py`: use a fake transport (`httpx.MockTransport`) or monkeypatch `app.kb._get`, fed from the real files under `plumbing-kb/dist/v1` or from `plumbing-kb/scripts/build_dist.py` output.
  - disabled when `PLUMBING_KB_URL` is empty
  - network error returns `None`
  - "moen 1222 shower cartridge stuck" matches one part and includes sources with author, URL and licence
  - "moen shower cartridge" is ambiguous: links only
  - "fix a dripping faucet", "patch drywall" match nothing
  - a `stop` plan never gets a `library`
  - `library` never changes `plan`
- `tests/test_planner.py`: with `MOCK_LLM=1` and the fake library, check `/api/analyze` returns `library` and the plan is unchanged; with the library off the JSON has no `library` key.
- Run `pytest -q` from the repo root. It must stay green and offline.

### 5.8 Docs
- `README.md`: a short "Optional: Plumbing Plan B Library" section with the env var and a note on the licence.
- `CHANGELOG.md`: one line under "Unreleased".
- Keep `AGENTS.md` unchanged except one bullet under Layout: `plumbing-kb/  separate plumbing knowledge base (static JSON API)`.

## 6. The `library` block returned by the planner API
Absent unless a clear match exists.
```json
"library": {
  "label": "Extra from the Plumbing Plan B Library (reference data, adds to the plan above)",
  "ambiguous": false,
  "fixtures": [
    {"fixture_id": "moen_positemp_1222", "part": "Moen Posi-Temp single-handle shower valve",
     "oem_part_number": "1222", "part_number_verified": true,
     "url": "https://researchsite.github.io/plan-b-kit/#moen_positemp_1222", "requires_attribution": true}
  ],
  "highlights": [
    {"title": "Cartridge will not pull out", "likelihood": "high",
     "point_of_no_return": "Do not pry against or hammer the valve body. ...",
     "plan_b_steps": ["...", "..."], "rescue_tools": ["Cartridge puller (any brand that fits your valve)"],
     "sources": [{"source_title": "Pulling out a 1222 moen shower cartridge that won't turn",
                  "source_url": "https://diy.stackexchange.com/questions/63915/...", "source_author": "Jimmy",
                  "source_license": "CC BY-SA 3.0", "license_url": "https://creativecommons.org/licenses/by-sa/3.0/"}]}
  ],
  "license": {"dataset_license": "CC BY-SA 4.0", "dataset_license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
              "required_notice": "...", "disclaimer": "..."}
}
```
When `ambiguous` is true, `highlights` is empty and `fixtures` has 2 entries (links only).

## 7. Manual test script
Local, with `MOCK_LLM=1` and `PLUMBING_KB_URL=http://localhost:8000` while `python plumbing-kb/scripts/dev_server.py` runs in another terminal:
```bash
uvicorn app.main:app --reload
curl -s localhost:8001/api/health            # library.enabled true (use the port you run on)
curl -s localhost:8001/api/library/status
curl -s -X POST localhost:8001/api/plan-text -H 'content-type: application/json' \
  -d '{"description":"my moen 1222 shower cartridge is stuck"}'     # has library with sources
curl -s -X POST localhost:8001/api/plan-text -H 'content-type: application/json' \
  -d '{"description":"fix a dripping faucet"}'                      # no library key
```
Then unset `PLUMBING_KB_URL` and confirm the responses are identical to today's. Open the web UI and check: the card appears under the plan with credits and a working "See the full part" link, and no `innerHTML` anywhere.

## 8. Acceptance checklist
- [ ] Off by default; with the variable unset the API output is byte-for-byte as before.
- [ ] No new AI calls; no extra latency when the Library is down (3 s cap, parallel or cached).
- [ ] `stop` results never carry `library`.
- [ ] Every shown source has author, licence and link; the notice and disclaimer are visible.
- [ ] Ambiguous matches show links only.
- [ ] UI uses `textContent`; links only when `https://`.
- [ ] `pytest -q` green offline; new tests listed in 5.7.
- [ ] `CHANGELOG.md`, `README.md`, `.env.example`, `render.yaml` updated.

## 9. Out of scope for now
- Showing Library photos in the main app (needs the image credit rules in section 4 and real, licensed photos first).
- Making the Library the source for `jobs.json` jobs.
- Writing to the Library from the app.

## 10. Reference
- Library source: `plumbing-kb/` (README, TODO, `scripts/`, `data/`, `site/`).
- Live site: `https://<owner>.github.io/<repo>/` once Pages is on. Help for first-time DIYers: `/help.html`.
- Existing supplement (working today): `fetch-agent/kb_supplement.py` + `tests/test_kb_supplement.py`.
