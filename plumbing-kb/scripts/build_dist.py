#!/usr/bin/env python3
"""Compile plumbing-kb/data/ into the static API in plumbing-kb/dist/.

Output (served as-is by GitHub Pages, so every file is a JSON endpoint):
  dist/index.html                  search UI (from site/index.html)
  dist/llms.txt                    plain-text pointer for AI agents
  dist/v1/meta.json                version + counts
  dist/v1/fixtures_index.json      one summary row per fixture (search-ready)
  dist/v1/fixtures/<id>.json       full fixture
  dist/v1/failures.json            every failure mode, flattened, with rescue tools resolved
  dist/v1/tools_catalog.json       tool catalog
  dist/v1/image_manifest.json      every image with license + verification flag
  dist/v1/license.json             dataset licence, attribution rules, disclaimer, licence URLs
  dist/v1/attribution.json         every community Q&A source (CC BY-SA) with author, licence and where used

Run from anywhere: python plumbing-kb/scripts/build_dist.py
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_kb import validate  # noqa: E402

API_VERSION = "v1"
TIER_ORDER = ["MANDATORY", "PRE_JOB_INSURANCE", "CONTINGENCY_ONLY"]


def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_kb(root: Path = ROOT) -> tuple[dict, list[dict]]:
    catalog = load(root / "data" / "tools_catalog.json")
    fixtures = [load(p) for p in sorted((root / "data" / "fixtures").glob("*.json"))]
    return catalog, fixtures


def tool_lookup(catalog: dict) -> dict[str, dict]:
    return {t["tool_id"]: t for t in catalog["tools"]}


def insurance_tool_ids(fixture: dict) -> list[str]:
    seen: list[str] = []
    for task in fixture["tasks"]:
        for ref in task["tools"]:
            if ref["tier"] == "PRE_JOB_INSURANCE" and ref["tool_id"] not in seen:
                seen.append(ref["tool_id"])
    return seen


def index_row(fixture: dict, tools: dict[str, dict]) -> dict:
    sourced = bool(fixture_sources(fixture))
    fid = fixture["fixture_id"]
    failures = [(t["task_id"], f) for t in fixture["tasks"] for f in t["failure_modes"]]
    insurance = insurance_tool_ids(fixture)
    # Card photo: prefer a real (non-placeholder) one, in a sensible order; else the first image.
    order = {"INSTALLED_INTACT": 0, "OEM_CLEAN": 1, "CALCIFIED_STUCK": 2, "BROKEN_INSIDE_VALVE": 3}
    real = sorted((i for i in fixture["images"] if not i.get("needs_url_verification")), key=lambda i: order[i["state"]])
    thumb = real[0] if real else next((i for i in fixture["images"] if i["state"] == "OEM_CLEAN"), fixture["images"][0])
    search_bits = [
        fixture["brand"], fixture["model_series"], fixture["oem_part_number"], fixture["category"].replace("_", " "),
        *fixture["visual_identifiers"],
        *[t["task_name"] for t in fixture["tasks"]],
        *[f["title"] for _, f in failures],
        *[tools[t]["canonical_name"] for t in insurance if t in tools],
    ]
    return {
        "fixture_id": fid,
        "brand": fixture["brand"],
        "model_series": fixture["model_series"],
        "oem_part_number": fixture["oem_part_number"],
        "part_number_verified": fixture.get("part_number_verified", False),
        "category": fixture["category"],
        "visual_identifiers": fixture["visual_identifiers"],
        "task_names": [t["task_name"] for t in fixture["tasks"]],
        "estimated_minutes": max(t["estimated_minutes"] for t in fixture["tasks"]),
        "failure_count": len(failures),
        "high_likelihood_failures": sum(1 for _, f in failures if f.get("likelihood") == "high"),
        "failure_titles": [f["title"] for _, f in failures],
        "unverified_tools": sorted({tools[r["tool_id"]]["canonical_name"] for t in fixture["tasks"] for r in t["tools"]
                                    if r["tool_id"] in tools and tools[r["tool_id"]].get("needs_verification")}),
        "has_real_photos": any(not i.get("needs_url_verification") for i in fixture["images"]),
        "requires_attribution": sourced,
        "license": "CC BY-SA 4.0",
        "sourced_failures": sum(1 for _, f in failures if f.get("sources")),
        "insurance_tool_ids": insurance,
        "insurance_tool_names": [tools[t]["canonical_name"] for t in insurance if t in tools],
        "insurance_cost_usd": round(sum(tools[t]["avg_cost_usd"] for t in insurance if t in tools), 2),
        "thumbnail": {"url": thumb["url"], "state": thumb["state"], "needs_url_verification": bool(thumb.get("needs_url_verification")),
                      "alt": thumb["vision_description"], "source_license": thumb["source_license"], "source_author": thumb.get("source_author", ""),
                      "source_url": thumb.get("source_url", ""),
                      "requires_attribution": thumb["source_license"] not in ("CC0", "Public Domain", "Manufacturer-Permitted", "PLACEHOLDER")},
        "detail_url": f"fixtures/{fid}.json",
        "search_text": " ".join(search_bits).lower(),
    }


def flatten_failures(fixtures: list[dict], tools: dict[str, dict], lic: dict | None = None) -> list[dict]:
    out = []
    for fx in fixtures:
        for task in fx["tasks"]:
            for fm in task["failure_modes"]:
                out.append({
                    "fixture_id": fx["fixture_id"],
                    "brand": fx["brand"],
                    "model_series": fx["model_series"],
                    "task_id": task["task_id"],
                    "task_name": task["task_name"],
                    **fm,
                    "requires_attribution": bool(fm.get("sources")),
                    "license": "CC BY-SA 4.0",
                    "license_url": "../license.json",
                    "rescue_tools": [
                        {"tool_id": t, "canonical_name": tools[t]["canonical_name"], "avg_cost_usd": tools[t]["avg_cost_usd"]}
                        for t in fm.get("rescue_tool_ids", []) if t in tools
                    ],
                })
    return out


def attribution(fixtures: list[dict]) -> list[dict]:
    """Every community source used, once, with the fixtures it informed (CC BY-SA requires this)."""
    by_url: dict[str, dict] = {}
    for fx in fixtures:
        for task in fx["tasks"]:
            for fm in task["failure_modes"]:
                for src in fm.get("sources", []):
                    row = by_url.setdefault(src["source_url"], {**src, "used_in": []})
                    if fx["fixture_id"] not in row["used_in"]:
                        row["used_in"].append(fx["fixture_id"])
    return sorted(by_url.values(), key=lambda r: r["source_url"])


def image_manifest(fixtures: list[dict], lic: dict | None = None) -> list[dict]:
    lic = lic or load_license()
    out = []
    for fx in fixtures:
        for img in fx["images"]:
            out.append({"fixture_id": fx["fixture_id"], **img,
                        "requires_attribution": needs_credit(img["source_license"], lic),
                        "license_url": lic["license_urls"].get(img["source_license"], ""),
                        "display_ok": not img.get("needs_url_verification", False)})
    return out


def load_license(root: Path = ROOT) -> dict:
    return load(root / "data" / "license.json")


def needs_credit(license_name: str, lic: dict) -> bool:
    return license_name not in lic["attribution_free_image_licenses"]


def fixture_sources(fixture: dict) -> list[dict]:
    seen: dict[str, dict] = {}
    for task in fixture["tasks"]:
        for fm in task["failure_modes"]:
            for src in fm.get("sources", []):
                seen.setdefault(src["source_url"], src)
    return list(seen.values())


def with_license(fixture: dict, lic: dict) -> dict:
    """The fixture as served: the same data plus a licence block an app can display as-is."""
    sources = fixture_sources(fixture)
    images = []
    for img in fixture["images"]:
        img = dict(img)
        img["requires_attribution"] = needs_credit(img["source_license"], lic)
        img["license_url"] = lic["license_urls"].get(img["source_license"], "")
        img["display_ok"] = not img.get("needs_url_verification", False)
        images.append(img)
    return {**fixture, "images": images, "license": {
        "dataset_license": lic["dataset_license"]["name"], "dataset_license_url": lic["dataset_license"]["url"],
        "requires_attribution": bool(sources) or any(i["requires_attribution"] and i["display_ok"] for i in images),
        "required_notice": lic["required_notice"], "disclaimer": lic["disclaimer"],
        "sources": [{**s, "license_url": lic["license_urls"].get(s["source_license"], "")} for s in sources],
        "details": "../license.json"}}


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build(root: Path = ROOT) -> Path:
    errors, _ = validate(root)
    if errors:
        raise SystemExit("refusing to build: validation failed (run validate_kb.py)")

    catalog, fixtures = load_kb(root)
    tools = tool_lookup(catalog)
    lic = load_license(root)
    dist = root / "dist"
    if dist.exists():  # clear contents, not the folder: a dev server may be holding it open (Windows)
        for child in dist.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    v1 = dist / API_VERSION

    index = [index_row(fx, tools) for fx in fixtures]
    write_json(v1 / "fixtures_index.json", index)
    write_json(v1 / "tools_catalog.json", catalog)
    write_json(v1 / "image_manifest.json", image_manifest(fixtures, lic))
    credits = attribution(fixtures)
    write_json(v1 / "license.json", {
        **lic,
        "licenses_in_use": sorted({c["source_license"] for c in credits} | {i["source_license"] for f in fixtures for i in f["images"] if i["source_license"] != "PLACEHOLDER"}),
        "attribution_url": "attribution.json",
        "counts": {"community_sources": len(credits)}})
    write_json(v1 / "attribution.json", attribution(fixtures))
    write_json(v1 / "failures.json", flatten_failures(fixtures, tools))
    for fx in fixtures:
        write_json(v1 / "fixtures" / f"{fx['fixture_id']}.json", with_license(fx, lic))
    write_json(v1 / "meta.json", {
        "api_version": API_VERSION,
        "catalog_version": catalog["catalog_version"],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "counts": {
            "fixtures": len(fixtures),
            "failure_modes": sum(r["failure_count"] for r in index),
            "tools": len(catalog["tools"]),
            "images": sum(len(f["images"]) for f in fixtures),
            "community_sources": len(attribution(fixtures)),
        },
        "license": {"name": lic["dataset_license"]["name"], "url": lic["dataset_license"]["url"], "required_notice": lic["required_notice"], "details": "license.json"},
        "note": "General guidance, not professional advice. Part numbers marked part_number_verified=false must be checked with the manufacturer.",
    })

    for name in ("index.html", "help.html", "llms.txt"):
        src = root / "site" / name
        if src.exists():
            shutil.copy2(src, dist / name)
    (dist / ".nojekyll").write_text("", encoding="utf-8")
    return dist


def main() -> int:
    dist = build()
    n = len(list((dist / API_VERSION / "fixtures").glob("*.json")))
    print(f"built {dist} ({n} fixtures)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
