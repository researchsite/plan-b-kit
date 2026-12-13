"""Curated Plan B knowledge base (app/knowledge/jobs.json)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

JOBS_PATH = Path(__file__).resolve().parent / "knowledge" / "jobs.json"

REQUIRED_FIELDS = {
    "id", "name", "keywords", "difficulty", "time", "verified",
    "tools", "materials", "goes_wrong", "stop_and_call_pro",
}
REQUIRED_GOES_WRONG = {"problem", "why", "plan_b_tool", "tip"}


@lru_cache(maxsize=1)
def load_jobs() -> dict[str, dict]:
    data = json.loads(JOBS_PATH.read_text(encoding="utf-8"))
    jobs = {}
    for job in data["jobs"]:
        missing = REQUIRED_FIELDS - job.keys()
        if missing:
            raise ValueError(f"Job {job.get('id')} is missing fields: {sorted(missing)}")
        for item in job["goes_wrong"]:
            gap = REQUIRED_GOES_WRONG - item.keys()
            if gap:
                raise ValueError(f"Job {job['id']} goes_wrong item missing: {sorted(gap)}")
        if job["id"] in jobs:
            raise ValueError(f"Duplicate job id: {job['id']}")
        jobs[job["id"]] = job
    return jobs


def catalog_for_prompt() -> str:
    """One line per job, short, so the classifier prompt stays cheap."""
    return "\n".join(
        f"- {job_id}: {job['name']} (e.g. {', '.join(job['keywords'][:4])})"
        for job_id, job in load_jobs().items()
    )


def get_job(job_id: str) -> dict | None:
    return load_jobs().get(job_id)
