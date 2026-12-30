"""Unified runtime container wiring sociality, ToM, refutation, and optional memory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import HumanityConfig
from .memory import MemoryStore
from .refutation import RefutationEngine
from .social import SocialStore
from .storage import HumanityDB
from .tom import TheoryOfMindEngine


@dataclass(slots=True)
class HumanityRuntime:
    config: HumanityConfig
    db: HumanityDB
    social: SocialStore
    tom: TheoryOfMindEngine
    refutation: RefutationEngine
    memory: MemoryStore | None

    @classmethod
    def create(
        cls,
        *,
        config: HumanityConfig | None = None,
        db_path: Path | str | None = None,
        enable_memory: bool | None = None,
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
        memory = MemoryStore(db) if cfg.enable_memory else None
        tom = TheoryOfMindEngine(social, memory)
        refutation = RefutationEngine(db, overthinking_patience=cfg.overthinking_patience)
        return cls(
            config=cfg,
            db=db,
            social=social,
            tom=tom,
            refutation=refutation,
            memory=memory,
        )

    def close(self) -> None:
        self.db.close()
