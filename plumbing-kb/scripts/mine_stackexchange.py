#!/usr/bin/env python3
"""Mine DIY plumbing failure stories from a Stack Exchange data dump.

Input: Posts.xml (streamed, never loaded whole) or a Parquet file with the same
columns, from the DIY site dump (diy.stackexchange.com, available through the
Stack Exchange data dump on archive.org). Output: reviewable drafts in
plumbing-kb/data/candidates/*.json. Nothing here is published automatically.

Pass 1 streams questions that look like "it got stuck / broke / stripped" jobs.
Pass 2 streams again for their accepted answers.
Each pair goes to an LLM (GEMINI_API_KEY or OPENAI_API_KEY) that extracts one
failure mode; without a key, --no-llm writes a heuristic draft for human editing.
Drafts are checked against the candidate schema and the safety linter before they
are written. Posts are CC BY-SA, so every draft carries source_url, author and licence.

  python plumbing-kb/scripts/mine_stackexchange.py Posts.xml --limit 20
  python plumbing-kb/scripts/mine_stackexchange.py Posts.parquet --no-llm --limit 5

No dump? Query the public Stack Exchange API instead (no key; about 300 requests/day per IP).
Raw question + accepted-answer pairs are cached in plumbing-kb/.cache/se/ for review:
  python plumbing-kb/scripts/mine_stackexchange.py --api --query "moen 1222 cartridge stuck" --query "wax ring flange" --no-llm
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterator

import requests
from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_kb import lint_text  # noqa: E402

OUT_DIR = ROOT / "data" / "candidates"
SITE = "https://diy.stackexchange.com"

TAG_HINTS = {"plumbing", "faucet", "shower", "toilet", "sink", "drain", "valve", "pipe", "water-supply", "bathtub", "cartridge"}
TROUBLE = re.compile(r"\b(stuck|seized|stripped|broke|broken|snapped|won'?t (?:come|budge|turn)|frozen|corroded|calcified|cross[- ]threaded|leaks? (?:again|after))\b", re.I)
PART = re.compile(r"\b(cartridge|bonnet|stem|ferrule|compression|angle stop|shutoff|wax ring|flange|fill valve|p-?trap|strainer|supply line)\b", re.I)
TOOL_WORDS = re.compile(r"\b(puller|extractor|wrench|hacksaw|multi-?tool|oscillating|pick set|penetrating oil|nipple|basin wrench|repair ring|spacer)\b", re.I)
TAG_RE = re.compile(r"<[^>]+>")


# ------------------------------------------------------------------- readers
def iter_xml_rows(path: Path) -> Iterator[dict]:
    for _, elem in ET.iterparse(str(path), events=("end",)):
        if elem.tag == "row":
            yield dict(elem.attrib)
        elem.clear()


def iter_parquet_rows(path: Path) -> Iterator[dict]:
    try:
        import pyarrow.parquet as pq
    except ImportError:
        sys.exit("Parquet input needs pyarrow: pip install pyarrow")
    for batch in pq.ParquetFile(str(path)).iter_batches(batch_size=5000):
        for row in batch.to_pylist():
            yield {k: ("" if v is None else str(v)) for k, v in row.items()}


def iter_rows(path: Path) -> Iterator[dict]:
    return iter_parquet_rows(path) if path.suffix == ".parquet" else iter_xml_rows(path)


def clean(body: str, limit: int = 2500) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", body))).strip()[:limit]


def licence_for(created: str) -> str:
    """Stack Exchange content: CC BY-SA 4.0 from 2018-05-02, 3.0 from 2011-04-08, else 2.5."""
    day = created[:10]
    if day >= "2018-05-02":
        return "CC BY-SA 4.0"
    if day >= "2011-04-08":
        return "CC BY-SA 3.0"
    return "CC BY-SA 2.5"


# ---------------------------------------------------------------- selection
def is_candidate_question(row: dict) -> bool:
    if row.get("PostTypeId") != "1" or not row.get("AcceptedAnswerId"):
        return False
    tags = set(re.findall(r"[<|]([^<>|]+)[>|]", row.get("Tags", "")))
    text = f"{row.get('Title', '')} {clean(row.get('Body', ''), 1500)}"
    return bool(tags & TAG_HINTS) and bool(TROUBLE.search(text)) and bool(PART.search(text))


def find_candidates(path: Path, limit: int) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for row in iter_rows(path):
        if is_candidate_question(row):
            found[row["AcceptedAnswerId"]] = row
            if len(found) >= limit * 3:  # over-collect: some answers will be unusable
                break
    return found


def attach_answers(path: Path, wanted: dict[str, dict]) -> list[tuple[dict, dict]]:
    pairs = []
    for row in iter_rows(path):
        if row.get("PostTypeId") == "2" and row.get("Id") in wanted:
            pairs.append((wanted[row["Id"]], row))
            if len(pairs) == len(wanted):
                break
    return pairs


# ------------------------------------------------------------------ API mode
API = "https://api.stackexchange.com/2.3"
CACHE_DIR = ROOT / ".cache" / "se"


def _api(path: str, params: dict, site: str) -> dict:
    r = requests.get(f"{API}{path}", params={**params, "site": site}, timeout=30)
    r.raise_for_status()
    data = r.json()
    if data.get("backoff"):
        time.sleep(min(int(data["backoff"]), 30))
    return data


def api_pairs(queries: list[str], tagged: str, site: str, pagesize: int) -> list[tuple[dict, dict]]:
    """Question + accepted answer pairs from the live API, shaped like the dump rows."""
    questions: dict[int, dict] = {}
    for q in queries:
        data = _api("/search/advanced", {"q": q, "tagged": tagged, "accepted": "True", "sort": "votes", "order": "desc",
                                         "pagesize": pagesize, "filter": "withbody"}, site)
        for item in data.get("items", []):
            questions.setdefault(item["question_id"], item)
        time.sleep(0.3)
    answers: dict[int, dict] = {}
    ids = [str(q["accepted_answer_id"]) for q in questions.values() if q.get("accepted_answer_id")]
    for i in range(0, len(ids), 50):
        data = _api("/answers/" + ";".join(ids[i:i + 50]), {"filter": "withbody"}, site)
        for item in data.get("items", []):
            answers[item["answer_id"]] = item
        time.sleep(0.3)
    pairs = []
    for q in questions.values():
        a = answers.get(q.get("accepted_answer_id"))
        if not a:
            continue
        lic = a.get("content_license", "")
        qrow = {"Id": str(q["question_id"]), "Title": html.unescape(q["title"]), "Body": q.get("body", ""), "Link": q["link"]}
        arow = {"Id": str(a["answer_id"]), "Body": a.get("body", ""), "ContentLicense": lic,
                "OwnerDisplayName": html.unescape(a.get("owner", {}).get("display_name", "")),
                "OwnerLink": a.get("owner", {}).get("link", ""), "Score": str(a.get("score", 0))}
        pairs.append((qrow, arow))
    return pairs


# ----------------------------------------------------------------------- LLM
PROMPT = """You extract ONE DIY plumbing failure mode from a Q&A pair for a safety-first knowledge base.
Return only JSON with keys: title, description, point_of_no_return_warning, contingency_steps (array of short steps),
rescue_tools_mentioned (array of tool names), fixture_hint (brand/model/part if stated, else "").
Rules: use only facts present in the text; do not invent part numbers or prices; never suggest open flame near plastic pipe,
petroleum products on rubber seals, or mixing bleach with ammonia or drain cleaners; if the fix involves gas, electrical or
structural work, say to call a licensed pro. If the pair has no clear failure and fix, return {"skip": true}.

QUESTION: %s
ACCEPTED ANSWER: %s"""


def call_llm(question: str, answer: str) -> dict | None:
    prompt = PROMPT % (question, answer)
    gem, oai = os.getenv("GEMINI_API_KEY"), os.getenv("OPENAI_API_KEY")
    if gem:
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": gem},
            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 700}},
            timeout=40,
        )
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    elif oai:
        r = requests.post(
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1") + "/chat/completions",
            headers={"Authorization": f"Bearer {oai}"},
            json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "response_format": {"type": "json_object"},
                  "max_tokens": 700, "messages": [{"role": "user", "content": prompt}]},
            timeout=40,
        )
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    else:
        return None
    data = json.loads(text)
    return None if data.get("skip") else data


def heuristic(question: str, answer: str, title: str) -> dict:
    tools = sorted({m.group(0).lower() for m in TOOL_WORDS.finditer(answer)})
    return {
        "title": title[:120],
        "description": question[:400],
        "point_of_no_return_warning": "HUMAN REVIEW NEEDED: write the point of no return.",
        "contingency_steps": [answer[:400]],
        "rescue_tools_mentioned": tools,
        "fixture_hint": "",
    }


# ------------------------------------------------------------------- output
def build_candidate(q: dict, a: dict, data: dict, mode: str) -> dict:
    qid = q["Id"]
    return {
        "candidate_id": f"se_{qid}",
        "status": "needs_review",
        "fixture_hint": str(data.get("fixture_hint", ""))[:120],
        "source_url": q.get("Link") or f"{SITE}/q/{qid}",
        "source_author": a.get("OwnerDisplayName") or (f"Stack Exchange user {a['OwnerUserId']}" if a.get("OwnerUserId") else "Stack Exchange contributor"),
        "source_license": a.get("ContentLicense") or licence_for(a.get("CreationDate", "")),
        "extraction": mode,
        "rescue_tools_mentioned": [str(t)[:80] for t in data.get("rescue_tools_mentioned", [])][:8],
        "failure_mode": {
            "title": str(data["title"])[:140],
            "description": str(data["description"])[:600],
            "point_of_no_return_warning": str(data.get("point_of_no_return_warning", ""))[:400],
            "contingency_steps": [str(s)[:300] for s in data.get("contingency_steps", [])][:8],
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("posts", type=Path, nargs="?", help="Posts.xml or a .parquet file (omit with --api)")
    ap.add_argument("--api", action="store_true", help="query the Stack Exchange API instead of reading a dump")
    ap.add_argument("--query", action="append", default=[], help="API search text (repeat for several)")
    ap.add_argument("--tagged", default="plumbing", help="API tag filter (default: plumbing)")
    ap.add_argument("--site", default="diy", help="Stack Exchange site (default: diy)")
    ap.add_argument("--pagesize", type=int, default=15, help="results per query in API mode")
    ap.add_argument("--limit", type=int, default=20, help="max drafts to write")
    ap.add_argument("--no-llm", action="store_true", help="heuristic drafts only")
    ap.add_argument("--dry-run", action="store_true", help="print, do not write files")
    args = ap.parse_args()

    if args.api:
        if not args.query:
            sys.exit("--api needs at least one --query")
    elif not args.posts or not args.posts.exists():
        sys.exit(f"not found: {args.posts}")
    use_llm = not args.no_llm and bool(os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY"))
    if not args.no_llm and not use_llm:
        print("No GEMINI_API_KEY or OPENAI_API_KEY set: falling back to --no-llm heuristic drafts.")

    schema = json.loads((ROOT / "schema" / "fixture.schema.json").read_text(encoding="utf-8"))
    validator = Draft7Validator({"$ref": "#/definitions/candidate", "definitions": schema["definitions"]})

    if args.api:
        pairs = api_pairs(args.query, args.tagged, args.site, args.pagesize)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        for q, a in pairs:
            (CACHE_DIR / f"se_{q['Id']}.json").write_text(json.dumps({"question": q, "answer": a}, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{len(pairs)} question/answer pairs cached in {CACHE_DIR}")
    else:
        wanted = find_candidates(args.posts, args.limit)
        pairs = attach_answers(args.posts, wanted)
        print(f"{len(wanted)} candidate questions, {len(pairs)} with accepted answers")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written = rejected = 0
    for q, a in pairs:
        if written >= args.limit:
            break
        qtext = f"{q.get('Title', '')}. {clean(q.get('Body', ''), 1500)}"
        atext = clean(a.get("Body", ""), 1800)
        try:
            data = call_llm(qtext, atext) if use_llm else heuristic(qtext, atext, q.get("Title", "Untitled"))
        except (requests.RequestException, ValueError, KeyError, IndexError) as e:
            print(f"skip se_{q['Id']}: extractor error {type(e).__name__}")
            continue
        if not data or not data.get("title") or not data.get("description"):
            continue
        cand = build_candidate(q, a, data, "llm" if use_llm else "heuristic")

        problems = [f"schema: {e.message}" for e in validator.iter_errors(cand)]
        problems += [f"safety [{rid}]" for rid, _, _ in lint_text(" . ".join(_strings(cand["failure_mode"])))]
        if problems:
            rejected += 1
            print(f"reject se_{q['Id']}: {'; '.join(problems)}")
            continue
        if args.dry_run:
            print(json.dumps(cand, indent=2))
        else:
            (OUT_DIR / f"{cand['candidate_id']}.json").write_text(json.dumps(cand, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written += 1

    print(f"{'would write' if args.dry_run else 'wrote'} {written} draft(s), rejected {rejected}")
    return 0


def _strings(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    return []


if __name__ == "__main__":
    sys.exit(main())
