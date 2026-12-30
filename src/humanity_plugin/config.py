"""Configuration helpers for humanity-plugin."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def default_db_path() -> Path:
    explicit = os.getenv("HUMANITY_DB_PATH", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    plugin_data = os.getenv("PLUGIN_DATA", "").strip()
    if plugin_data:
        return Path(plugin_data).expanduser() / "humanity.db"
    return Path.home() / ".humanity-plugin" / "humanity.db"


@dataclass(frozen=True, slots=True)
class HumanityConfig:
    """Runtime configuration resolved from environment variables."""

    db_path: Path
    enable_memory: bool = True
    default_person_id: str = "user"
    default_window_seconds: int = 1800
    overthinking_patience: int = 2
    stop_hook_enforce_review: bool = True

    @classmethod
    def from_env(cls, db_path: Path | str | None = None) -> HumanityConfig:
        resolved = Path(db_path).expanduser() if db_path is not None else default_db_path()
        return cls(
            db_path=resolved,
            enable_memory=_env_bool("HUMANITY_ENABLE_MEMORY", True),
            default_person_id=os.getenv("HUMANITY_DEFAULT_PERSON", "user").strip() or "user",
            default_window_seconds=int(os.getenv("HUMANITY_WINDOW_SECONDS", "1800")),
            overthinking_patience=max(1, int(os.getenv("HUMANITY_OVERTHINKING_PATIENCE", "2"))),
            stop_hook_enforce_review=_env_bool("HUMANITY_STOP_ENFORCE_REVIEW", True),
        )
