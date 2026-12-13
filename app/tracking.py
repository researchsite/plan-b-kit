"""Server-side user reporting to Merry Shipmas (for the Fetch.ai agent channel).

Web visitors are counted by the /u.js script tag in static/index.html instead.
Matches the official Merry Shipmas Fetch.ai snippet: HMAC-SHA256 keyed by the
ingest key over "<project_id>:<channel>:<sender>", sent as hashed_person_id.
Never send raw ids, never log the key, never fail the user's request.
"""
from __future__ import annotations

import hashlib
import hmac
import logging

import httpx

log = logging.getLogger("planb.tracking")

FIELD_PROJECT = "project_id"
FIELD_CHANNEL = "channel"
FIELD_USER = "hashed_person_id"
HEADER_KEY = "X-MS-Ingest-Key"


def hashed_user(ingest_key: str, project_id: str, channel: str, sender: str) -> str:
    message = f"{project_id}:{channel}:{sender.strip()}".encode("utf-8")
    digest = hmac.new(ingest_key.strip().encode("utf-8"), message, hashlib.sha256).hexdigest()
    return "u_" + digest[:24]


def build_payload(project_id: str, channel: str, ingest_key: str, sender: str) -> dict:
    return {FIELD_PROJECT: project_id, FIELD_CHANNEL: channel,
            FIELD_USER: hashed_user(ingest_key, project_id, channel, sender)}


async def report_user(url: str, project_id: str, ingest_key: str, sender: str,
                      channel: str = "fetch") -> None:
    if not (ingest_key.strip() and sender.strip() and project_id):
        return
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            await client.post(url, json=build_payload(project_id, channel, ingest_key, sender),
                              headers={HEADER_KEY: ingest_key})
    except httpx.HTTPError as exc:  # never break the user's request
        log.warning("User report failed: %s", type(exc).__name__)
