#!/usr/bin/env python3
"""Point a fixture image at an external photo, with its licence and credit.

The photo stays where it is (we link to it, we do not copy it). This records the URL, the
licence and the author, checks the URL really serves an image, and validates the result.

  python plumbing-kb/scripts/set_image.py moen_positemp_1222 OEM_CLEAN \\
      --url https://upload.wikimedia.org/.../photo.jpg --license "CC BY-SA 4.0" \\
      --author "Jane Doe" --source-url https://commons.wikimedia.org/wiki/File:Photo.jpg

Use --image-id to pick one image when a fixture has several of the same state. If no image
matches, a new one is added (then --description is required). Add --check-only to test the
URL without writing. Allowed licences are listed in schema/fixture.schema.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_kb import validate  # noqa: E402

STATES = ["OEM_CLEAN", "INSTALLED_INTACT", "CALCIFIED_STUCK", "BROKEN_INSIDE_VALVE"]
UA = {"User-Agent": "plumbing-kb-set-image/1.0"}


def serves_image(url: str, timeout: float = 15) -> tuple[bool, str]:
    try:
        r = requests.get(url, headers=UA, timeout=timeout, stream=True, allow_redirects=True)
        ctype = r.headers.get("content-type", "")
        r.close()
        return r.status_code < 400 and ctype.startswith("image/"), f"{r.status_code} {ctype}"
    except requests.RequestException as e:
        return False, type(e).__name__


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fixture_id")
    ap.add_argument("state", choices=STATES)
    ap.add_argument("--url", required=True)
    ap.add_argument("--license", required=True, dest="license_name")
    ap.add_argument("--author", default="")
    ap.add_argument("--source-url", default="")
    ap.add_argument("--description", default="")
    ap.add_argument("--image-id", default="")
    ap.add_argument("--skip-check", action="store_true", help="do not test that the URL serves an image")
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()

    if not a.url.startswith("https://"):
        sys.exit("the image URL must start with https://")
    if not a.skip_check:
        ok, detail = serves_image(a.url)
        print(f"{'OK  ' if ok else 'FAIL'} {a.url} -> {detail}")
        if not ok:
            return 1
    if a.check_only:
        return 0

    path = ROOT / "data" / "fixtures" / f"{a.fixture_id}.json"
    if not path.exists():
        sys.exit(f"no such fixture: {a.fixture_id}")
    original = path.read_text(encoding="utf-8")
    doc = json.loads(original)

    matches = [i for i in doc["images"] if (i["image_id"] == a.image_id if a.image_id else i["state"] == a.state)]
    if len(matches) > 1:
        sys.exit("several images match; pass --image-id")
    if matches:
        img = matches[0]
    else:
        if len(a.description) < 10:
            sys.exit("no existing image for that state: pass --description (what the photo shows)")
        img = {"image_id": a.image_id or f"{a.fixture_id}_{a.state.lower()}", "state": a.state}
        doc["images"].append(img)
    img.update({"url": a.url, "source_license": a.license_name})
    if a.description:
        img["vision_description"] = a.description
    img.setdefault("vision_description", "Photo of the part.")
    for key, val in (("source_author", a.author), ("source_url", a.source_url)):
        if val:
            img[key] = val
    img.pop("needs_url_verification", None)

    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    errors, _ = validate()
    if errors:
        path.write_text(original, encoding="utf-8")
        print("Rejected, nothing changed:")
        for e in errors:
            print("  ERROR", e)
        return 1
    print(f"updated {path.name}: {img['image_id']} now points at the external photo. Rebuild to see it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
