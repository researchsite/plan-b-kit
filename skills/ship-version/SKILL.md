---
name: ship-version
description: Release a new Plan B Kit version tied to user or peer feedback, with changelog, tests, deploy and an announcement. Use whenever a user-visible change is ready, especially for the Merry Shipmas "Ship 1" feedback gate and the 40-point Progress score.
---

# Ship a version

Judges score **Progress (40/100)**: how far the project moves across shipped versions and feedback changes. Each version must show what changed and *why* (which feedback).

## Steps
1. **Collect the why.** Read new items in `data/feedback.jsonl` (export from the server first, since the free host disk can be wiped), peer notes from the Merry Shipmas app, and messages from users. Pick the 1–3 changes they point to.
2. **Make the change small.** One theme per version.
3. **Test.** Run `pytest -q`. It must pass. Run `MOCK_LLM=1 uvicorn app.main:app` and click through on a phone-sized window.
4. **Changelog.** In `CHANGELOG.md`, move Unreleased items under a new heading:
   ```
   ## v0.X — YYYY-MM-DD — <one-line theme>
   **Feedback that drove it:** "<quote or summary>" (peer tester / user)
   - Changed: ...
   - Result: ...
   ```
5. **Version.** Bump `version=` in `app/main.py`.
6. **Commit and tag.** `git commit -m "v0.X: <theme>"`, then `git tag v0.X`, then `git push --tags`.
7. **Deploy.** Push to main (the host auto-deploys). Check `/api/health` on the live URL.
8. **Publish in the event app.** Post the version update on app.merryshipmas.com, linked to the feedback it answers.
9. **Announce (optional).** One short LinkedIn or community post with a before/after screenshot.
