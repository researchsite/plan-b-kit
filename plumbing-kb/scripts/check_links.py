#!/usr/bin/env python3
"""Check every external image URL in the fixtures.

Placeholder images (needs_url_verification: true) are reported as warnings and
never fail the run. A verified image that is broken fails with exit code 1.

  python plumbing-kb/scripts/check_links.py [--workers 16] [--timeout 10] [--strict]

--strict also fails on unverified placeholders (use it once you have real photos).
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
UA = {"User-Agent": "plumbing-kb-link-check/1.0"}


def collect(root: Path = ROOT) -> list[dict]:
    items = []
    for path in sorted((root / "data" / "fixtures").glob("*.json")):
        fx = json.loads(path.read_text(encoding="utf-8"))
        for img in fx.get("images", []):
            items.append({
                "fixture_id": fx["fixture_id"], "image_id": img["image_id"], "url": img["url"],
                "unverified": bool(img.get("needs_url_verification")),
            })
    return items


def check(url: str, timeout: float) -> tuple[bool, str]:
    """HEAD first; some hosts reject HEAD, so fall back to a streamed GET."""
    try:
        r = requests.head(url, headers=UA, timeout=timeout, allow_redirects=True)
        if r.status_code < 400:
            return True, str(r.status_code)
        if r.status_code not in (400, 403, 405, 501):
            return False, str(r.status_code)
        with requests.get(url, headers=UA, timeout=timeout, stream=True, allow_redirects=True) as g:
            ok = g.status_code < 400
            return ok, str(g.status_code)
    except requests.RequestException as e:
        return False, type(e).__name__


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--strict", action="store_true", help="fail on unverified placeholders too")
    args = ap.parse_args()

    items = collect()
    failures, warnings = [], []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(check, it["url"], args.timeout): it for it in items}
        for fut in as_completed(futs):
            it = futs[fut]
            ok, detail = fut.result()
            if ok:
                continue
            line = f"{it['fixture_id']}/{it['image_id']}: {it['url']} -> {detail}"
            (warnings if it["unverified"] and not args.strict else failures).append(line)

    for w in sorted(warnings):
        print(f"WARN  (unverified placeholder) {w}")
    for f in sorted(failures):
        print(f"FAIL  {f}")
    print(f"\nchecked {len(items)} image URLs: {len(failures)} broken, {len(warnings)} unverified placeholders unreachable")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
