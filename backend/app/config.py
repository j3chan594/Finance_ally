"""Runtime configuration read from environment variables and the project .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# Variables already set in the environment (for example by docker --env-file) win over .env.
load_dotenv(PROJECT_ROOT / ".env", override=False)

DEFAULT_USER_ID = "default"
SCHEMA_DIR = BACKEND_DIR / "schema"


@dataclass(frozen=True)
class Settings:
    openrouter_api_key: str
    twelvedata_api_key: str
    llm_mock: bool
    db_path: Path
    static_dir: Path
    llm_model: str = "openrouter/openai/gpt-oss-120b"
    llm_timeout_seconds: float = 30.0


def load_settings() -> Settings:
    db_default = PROJECT_ROOT / "db" / "finally.db"
    static_default = PROJECT_ROOT / "frontend" / "out"
    return Settings(
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        twelvedata_api_key=os.environ.get("TWELVEDATA_API_KEY", "").strip(),
        llm_mock=os.environ.get("LLM_MOCK", "false").strip().lower() == "true",
        db_path=Path(os.environ.get("DB_PATH", str(db_default))),
        static_dir=Path(os.environ.get("STATIC_DIR", str(static_default))),
    )
