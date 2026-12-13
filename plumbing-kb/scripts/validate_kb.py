#!/usr/bin/env python3
"""Validate the plumbing knowledge base.

Checks, in order:
  1. tools_catalog.json and every fixtures/*.json against schema/fixture.schema.json
  2. every tool_id / rescue_tool_ids reference exists in the catalog
  3. deterministic safety linter (exit 1 on violation)
  4. CC BY-SA attribution (source_url + source_author required)

Run from anywhere: python plumbing-kb/scripts/validate_kb.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
SCHEMA_PATH = ROOT / "schema" / "fixture.schema.json"
CATALOG_PATH = ROOT / "data" / "tools_catalog.json"
FIXTURES_DIR = ROOT / "data" / "fixtures"

# ---------------------------------------------------------------- safety rules
NEGATION = re.compile(
    r"\b(never|do not|don't|dont|avoid|not|no|without|instead of|stay away|keep (?:it )?off|unsafe|dangerous)\b"
)
SEAL_WORDS = re.compile(r"\b(rubber|o-?rings?|seals?|gaskets?|washers?)\b")
GREASE_BAD = re.compile(r"(petroleum jelly|vaseline|wd-?40)")
FLAME = re.compile(r"(propane torch|blow ?torch|open flame|torch)")
PLASTIC_PIPE = re.compile(r"\b(pex|cpvc)\b")
BLEACH = re.compile(r"\bbleach\b")
AMMONIA_OR_DRAIN = re.compile(r"(ammonia|drain cleaner|drain opener)")

RULES = [
    ("petroleum-or-wd40-on-rubber",
     "petroleum jelly / Vaseline / WD-40 near rubber seals or O-rings",
     lambda s: bool(GREASE_BAD.search(s) and SEAL_WORDS.search(s))),
    ("flame-near-plastic-pipe",
     "propane torch / open flame near PEX or CPVC",
     lambda s: bool(FLAME.search(s) and PLASTIC_PIPE.search(s))),
    ("bleach-mix",
     "bleach mixed with ammonia or drain cleaner",
     lambda s: bool(BLEACH.search(s) and AMMONIA_OR_DRAIN.search(s))),
]


def _sentences(text: str) -> list[str]:
    return [p.strip().lower() for p in re.split(r"(?<=[.!?;:])\s+|\n", text) if p.strip()]


def lint_text(text: str) -> list[tuple[str, str, str]]:
    """Return [(rule_id, description, sentence)] for every violating sentence.

    A sentence that contains the dangerous combination *with* a warning word
    (never, do not, avoid ...) is a warning, not an instruction, and is allowed.
    """
    hits = []
    for sent in _sentences(text):
        for rule_id, desc, test in RULES:
            if test(sent) and not NEGATION.search(sent):
                hits.append((rule_id, desc, sent))
    return hits


def _walk_strings(node, path=""):
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk_strings(v, f"{path}[{i}]")
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _walk_strings(v, f"{path}.{k}" if path else k)


# ------------------------------------------------------------------ validation
def load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def schema_errors(validator: Draft7Validator, doc, label: str) -> list[str]:
    return [
        f"{label}: {'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
        for e in sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
    ]


def validate(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Return (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    schema = load_json(root / "schema" / "fixture.schema.json")
    fixture_v = Draft7Validator(schema)
    catalog_v = Draft7Validator({"$ref": "#/definitions/catalog", "definitions": schema["definitions"]})

    catalog = load_json(root / "data" / "tools_catalog.json")
    errors += schema_errors(catalog_v, catalog, "tools_catalog.json")
    tool_ids = [t.get("tool_id") for t in catalog.get("tools", [])]
    for tid in {t for t in tool_ids if tool_ids.count(t) > 1}:
        errors.append(f"tools_catalog.json: duplicate tool_id {tid!r}")
    known = set(tool_ids)

    lic_path = root / "data" / "license.json"
    if not lic_path.exists():
        errors.append("data/license.json is missing")
    else:
        lic = load_json(lic_path)
        for key in ("dataset_license", "required_notice", "attribution_rules", "disclaimer", "license_urls"):
            if not lic.get(key):
                errors.append(f"data/license.json: missing {key}")

    files = sorted((root / "data" / "fixtures").glob("*.json"))
    if not files:
        errors.append("no fixtures found in data/fixtures/")
    seen_ids: set[str] = set()

    for path in files:
        label = f"fixtures/{path.name}"
        try:
            doc = load_json(path)
        except json.JSONDecodeError as e:
            errors.append(f"{label}: invalid JSON: {e}")
            continue

        errs = schema_errors(fixture_v, doc, label)
        errors += errs
        if errs:
            continue

        fid = doc["fixture_id"]
        if fid + ".json" != path.name:
            errors.append(f"{label}: fixture_id {fid!r} must match the file name")
        if fid in seen_ids:
            errors.append(f"{label}: duplicate fixture_id {fid!r}")
        seen_ids.add(fid)

        # tool references
        for task in doc["tasks"]:
            for ref in task["tools"]:
                if ref["tool_id"] not in known:
                    errors.append(f"{label}: task {task['task_id']}: unknown tool_id {ref['tool_id']!r}")
            for fm in task["failure_modes"]:
                for tid in fm.get("rescue_tool_ids", []):
                    if tid not in known:
                        errors.append(f"{label}: failure {fm['failure_id']}: unknown rescue tool {tid!r}")
            if not any(r["tier"] == "PRE_JOB_INSURANCE" for r in task["tools"]):
                warnings.append(f"{label}: task {task['task_id']} has no PRE_JOB_INSURANCE tool (the Plan B part)")

        # CC BY-SA attribution
        for img in doc["images"]:
            lic_name = img["source_license"]
            if lic_name.startswith("CC BY"):  # BY and BY-SA both require credit
                for field in ("source_url", "source_author"):
                    if not img.get(field):
                        errors.append(f"{label}: image {img['image_id']}: {lic_name} requires {field}")
            if lic_name == "Manufacturer-Permitted" and not img.get("source_url"):
                errors.append(f"{label}: image {img['image_id']}: Manufacturer-Permitted requires source_url (where the permission is)")
            if not img.get("needs_url_verification"):
                host = img["url"].split("/")[2] if "//" in img["url"] else ""
                if lic_name == "PLACEHOLDER" or host.endswith("example.com"):
                    errors.append(f"{label}: image {img['image_id']}: a verified image needs a real licence and URL (got {lic_name} {host})")
                if not img["url"].startswith("https://"):
                    errors.append(f"{label}: image {img['image_id']}: verified images must use https")

        for task in doc["tasks"]:
            for fm in task["failure_modes"]:
                for src in fm.get("sources", []):
                    if not src["source_url"].startswith("https://") or not src["source_author"].strip():
                        errors.append(f"{label}: failure {fm['failure_id']}: source needs a https URL and an author")

        pending = sum(1 for i in doc["images"] if i.get("needs_url_verification"))
        if pending:
            warnings.append(f"{label}: {pending}/{len(doc['images'])} image URLs still need verification")

        # safety linter over every string in the fixture
        for p, text in _walk_strings(doc):
            for rule_id, desc, sent in lint_text(text):
                errors.append(f"{label}: SAFETY [{rule_id}] {desc} at {p}: {sent!r}")

    # tool catalog notes go through the linter too
    for p, text in _walk_strings(catalog):
        for rule_id, desc, sent in lint_text(text):
            errors.append(f"tools_catalog.json: SAFETY [{rule_id}] {desc} at {p}: {sent!r}")

    return errors, warnings


def main() -> int:
    errors, warnings = validate()
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    n = len(list((ROOT / "data" / "fixtures").glob("*.json")))
    if errors:
        print(f"\nFAILED: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"\nOK: {n} fixtures validated, {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
