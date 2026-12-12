"""Settings loaded from .env in the repository root."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    api_key: str | None
    base_url: str
    model: str
    mock: bool          # replay cached LLM answers only
    autocommit: bool    # commit approved artefacts with the agent as author
    showcases_dir: Path
    cache_dir: Path
    replay: bool = False   # AISE_MOCK=auto: recorded answers first, the model only for new steps
    self_check: bool = False   # agents check their answer with a submit tool (D40); off: plain answers (D37)


def get_settings() -> Settings:
    return Settings(
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model=os.getenv("LLM_MODEL", "deepseek/deepseek-v4.1-flash-1017"),
        mock=os.getenv("AISE_MOCK", "0") == "1",
        autocommit=os.getenv("AISE_AUTOCOMMIT", "0") == "1",
        showcases_dir=Path(os.getenv("AISE_SHOWCASES_DIR") or ROOT / "showcases"),
        cache_dir=ROOT / ".cache" / "llm",
        replay=os.getenv("AISE_MOCK", "0") == "auto",
        self_check=os.getenv("AISE_SELF_CHECK", "1") == "1",
    )
