"""Unified runtime container wiring sociality, ToM, refutation, and optional memory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .config import HumanityConfig
from .refutation import RefutationEngine
from .social import SocialStore
from .storage import HumanityDB
from .tom import MemoryReader, TheoryOfMindEngine


class MemoryStoreProtocol(MemoryReader, Protocol):
    """Full optional memory store interface implemented by humanity-memory."""

    def remember(
        self,
        *,
        content: str,
        kind: str = "observation",
        person_id: str = "user",
        tags: list[str] | None = None,
        salience: float = 0.7,
    ) -> dict[str, Any]: ...

    def link(
        self,
        *,
        source_id: str,
        target_id: str,
        link_type: str = "related_to",
        note: str = "",
    ) -> dict[str, str]: ...


@dataclass(slots=True)
class HumanityRuntime:
    config: HumanityConfig
    db: HumanityDB
    social: SocialStore
    tom: TheoryOfMindEngine
    refutation: RefutationEngine
    memory: MemoryStoreProtocol | None

    @classmethod
    def create(
        cls,
        *,
        config: HumanityConfig | None = None,
        db_path: Path | str | None = None,
        enable_memory: bool | None = None,
        memory: MemoryStoreProtocol | None = None,
    ) -> HumanityRuntime:
        cfg = config or HumanityConfig.from_env(db_path=db_path)
        if enable_memory is not None:
            cfg = HumanityConfig(
                db_path=cfg.db_path,
                enable_memory=enable_memory,
                default_person_id=cfg.default_person_id,
                default_window_seconds=cfg.default_window_seconds,
                overthinking_patience=cfg.overthinking_patience,
                stop_hook_enforce_review=cfg.stop_hook_enforce_review,
            )
        db = HumanityDB(cfg.db_path)
        social = SocialStore(db)
        resolved_memory: MemoryStoreProtocol | None = memory
        if resolved_memory is None and cfg.enable_memory:
            try:
                from humanity_memory import MemoryStore
            except ImportError:
                resolved_memory = None
            else:
                resolved_memory = MemoryStore(db)
        tom = TheoryOfMindEngine(social, resolved_memory)
        refutation = RefutationEngine(db, overthinking_patience=cfg.overthinking_patience)
        return cls(
            config=cfg,
            db=db,
            social=social,
            tom=tom,
            refutation=refutation,
            memory=resolved_memory,
        )

    def close(self) -> None:
        self.db.close()
