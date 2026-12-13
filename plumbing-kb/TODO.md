# plumbing-kb: after-setup checklist

## 1. Turn on GitHub Pages (one time)
- [ ] Repo **Settings > Pages > Build and deployment > Source: GitHub Actions**.
- [ ] GitHub Pages on a *private* repo needs a paid plan. Make the repo public, or use a plan that allows it.
- [ ] Push to `main` (or run **plumbing-kb deploy** from the Actions tab). Site: `https://<owner>.github.io/<repo>/`; JSON at `.../v1/fixtures_index.json`.
- [ ] **Pages conflict check:** this repo had no other Pages workflow when this was added. A repo has only one Pages site. If you later add another Pages deployment (e.g. for the main app), it will replace this one. Merge them into one artifact.

## 2. Replace placeholder images
- [x] 13 community photos (CC BY-SA, credited to the uploader) are in. Still placeholders: every "OEM clean" image and the branded fixtures (Delta, Kohler, Pfister, Fluidmaster, Moen 1225). Photos on i.sstatic.net are hotlinked, so re-run `check_links.py` now and then.
- A search of Wikimedia Commons found no usable photos of these parts, so all images are still placeholders. Take your own photos (you then own the licence) or get written permission.
- [ ] Every image URL is a placeholder (`https://example.com/plumbing-kb/placeholder/...`) tagged `needs_url_verification: true`.
- [ ] For each: find a photo you may use, then run `python plumbing-kb/scripts/set_image.py <fixture_id> <STATE> --url ... --license ... --author ... --source-url ...` (it checks the URL, sets the credit fields and removes the flag). Credit is required for CC BY and CC BY-SA.
- [ ] `python plumbing-kb/scripts/check_links.py` (add `--strict` once all are real). The weekly workflow `plumbing-kb link check` runs it every Monday 06:00 UTC.

## 3. Verify the facts
- [x] Part numbers checked against manufacturer and retailer listings and set `part_number_verified: true`: Moen 1222 and 1225 (and the 104421 puller), Delta RP46074 / RP19804 (13/14 series, split at 2006), Delta RP46463 / RP32104 (17 series), Kohler GP800820, Pfister 974-042 (replaced by 974-5299), Fluidmaster 400A.
- [x] Correction: Delta RP46074 / RP19804 are cartridges, not tools. The two fake Delta tools were removed.
- [ ] `series_cartridge_puller` (and Ona-style puller) still has `needs_verification`: no Delta-branded puller was found. Confirm a puller that fits each series before recommending a brand.
- [ ] Spot-check the Delta and Pfister year cutoffs on the maker's parts site.
- [ ] Review `avg_cost_usd` (rough estimates; Moen's own 104421 lists higher than the estimate).
- [ ] Have someone who does plumbing read every `point_of_no_return_warning` and `contingency_steps`.

## 4. Mine more failure modes
- [x] Mined ~85 Q&A pairs through the Stack Exchange API (`--api`), read them, and wrote up the relevant ones with attribution: 5 new fixtures (faucet install in tight spaces, valve stem leak, tub drain, PEX ring fitting, shower arm) plus extra failure modes on 8 existing ones.
- [ ] Mine more. API mode needs no key (about 300 requests a day): `python plumbing-kb/scripts/mine_stackexchange.py --api --query "ferrule" --query "bonnet nut" --no-llm`. Raw pairs land in `plumbing-kb/.cache/se/` (gitignored) for you to read; a pair is only useful once a person has paraphrased it into a fixture with its `sources` entry.
- [ ] Have a plumber check the new fixtures, in particular the shower arm one (thinly sourced) and the "last resort" steps (saw the tub drain flange, cut a PEX ring).
- [ ] (Alternative to the API) Download the DIY Stack Exchange data dump (Posts.xml) from the Stack Exchange data dump on archive.org.
- [ ] `python plumbing-kb/scripts/mine_stackexchange.py Posts.xml --limit 20` (set `GEMINI_API_KEY` or `OPENAI_API_KEY`; or `--no-llm`).
- [ ] Review `data/candidates/*.json`. Merge good ones by hand into a fixture, keeping attribution. Delete the rest.

## 5. Try the demo app locally
- [ ] `cd plumbing-kb && pip install -r requirements.txt && cp app/.env.example app/.env`
- [ ] Add one API key to `app/.env` (never commit it; it is gitignored).
- [ ] `uvicorn app.main:app --reload` then open http://127.0.0.1:8000. Without a key it is in DEMO mode.
- [ ] To read data from the live site instead of local files, set `KB_BASE_URL=https://<owner>.github.io/<repo>` in `app/.env`.

## 6. Nice to have
- [ ] Add more fixtures (use the schema; keep the safety rules).
- [ ] Add a short `CHANGELOG.md` line in the main project when this is announced (kept out of this commit to avoid touching existing files).

## 7. Wire it into the main app
- [ ] Give `plumbing-kb/INTEGRATION.md` to a coding session. It lists every endpoint, the licence display rules and the exact file-by-file changes.
