"""Settings loaded from environment variables (and a local .env file if present)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEBIUS_DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1"


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Tiny .env loader so we don't need an extra dependency. Real env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: float
    mock_llm: bool
    kb_url: str
    kb_timeout: float
    kb_cache_seconds: int
    daily_limit_per_ip: int
    max_upload_bytes: int
    agent_shared_secret: str
    ms_project_id: str
    ms_ingest_key: str
    ms_ingest_url: str

    @property
    def llm_ready(self) -> bool:
        return self.mock_llm or bool(self.llm_api_key and self.llm_model and self.llm_base_url)


def get_settings() -> Settings:
    load_dotenv()
    env = os.environ.get
    return Settings(
        llm_base_url=env("NEBIUS_BASE_URL") or NEBIUS_DEFAULT_BASE_URL,
        llm_api_key=env("NEBIUS_API_KEY", ""),
        llm_model=env("NEBIUS_MODEL_ID", ""),
        llm_timeout_seconds=min(float(env("LLM_TIMEOUT_SECONDS") or "14"), 15.0),
        mock_llm=env("MOCK_LLM", "0") == "1",
        kb_url=(env("PLUMBING_KB_URL") or "").strip().rstrip("/"),
        kb_timeout=float(env("PLUMBING_KB_TIMEOUT_SECONDS") or "3"),
        kb_cache_seconds=int(env("PLUMBING_KB_CACHE_SECONDS") or "3600"),
        daily_limit_per_ip=int(env("DAILY_LIMIT_PER_IP", "20")),
        max_upload_bytes=int(env("MAX_UPLOAD_BYTES", str(4 * 1024 * 1024))),
        agent_shared_secret=env("AGENT_SHARED_SECRET", ""),
        ms_project_id=env("MS_PROJECT_ID", ""),
        ms_ingest_key=env("MS_INGEST_KEY", ""),
        ms_ingest_url=env("MS_INGEST_URL", "https://app.merryshipmas.com/api/v1/public/users"),
    )
