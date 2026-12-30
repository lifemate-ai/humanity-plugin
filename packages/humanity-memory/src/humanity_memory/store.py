"""Optional lightweight associative memory with Global Workspace competition.

Inspired by embodied-codex's memory-mcp (predictive.py + workspace.py), implemented
with zero heavy ML dependencies (pure Python + SQLite + Unicode bigram/word overlap)
so it starts in milliseconds and can be cleanly toggled on/off via HUMANITY_ENABLE_MEMORY.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from humanity_core.storage import HumanityDB, from_json, new_id, to_json, utc_now

MEMORY_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    person_id TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'observation',
    content TEXT NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    salience REAL NOT NULL DEFAULT 0.6,
    activation_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_accessed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_person_kind
    ON memories (person_id, kind, created_at DESC);

CREATE TABLE IF NOT EXISTS memory_links (
    source_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    link_type TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY (source_id, target_id, link_type)
);
"""

WORD_RE = re.compile(r"[A-Za-z0-9_]+|[\u3040-\u30ff\u4e00-\u9fff]+", re.UNICODE)


def extract_terms(text: str) -> set[str]:
    """Extract lowercase words plus character bigrams for Japanese/CJK recall."""
    terms: set[str] = set()
    for chunk in WORD_RE.findall(text.lower()):
        terms.add(chunk)
        # Add character bigrams for CJK spans so Japanese compound phrases match robustly.
        if len(chunk) >= 2 and not chunk.isascii():
            for i in range(len(chunk) - 1):
                terms.add(chunk[i : i + 2])
    return terms


@dataclass(frozen=True, slots=True)
class _Candidate:
    row_id: str
    kind: str
    content: str
    tags: list[str]
    salience: float
    activation_count: int
    terms: set[str]
    relevance: float
    novelty: float
    prediction_error: float


class MemoryStore:
    """Optional associative memory store prioritizing rejection criteria & user preferences."""

    def __init__(self, db: HumanityDB) -> None:
        self.db = db
        self.db.executescript(MEMORY_SCHEMA_SQL)

    def remember(
        self,
        *,
        content: str,
        kind: str = "observation",
        person_id: str = "user",
        tags: list[str] | None = None,
        salience: float = 0.7,
    ) -> dict[str, Any]:
        mid = new_id("mem")
        now = utc_now()
        clean_tags = list(dict.fromkeys(t.strip() for t in (tags or []) if t.strip()))
        clamped_salience = max(0.0, min(1.0, float(salience)))
        self.db.execute(
            """
            INSERT INTO memories (
                id, person_id, kind, content, tags_json, salience,
                activation_count, created_at, last_accessed_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                mid,
                person_id,
                kind,
                content.strip(),
                to_json(clean_tags),
                clamped_salience,
                now,
                now,
            ),
        )
        return {
            "id": mid,
            "person_id": person_id,
            "kind": kind,
            "content": content.strip(),
            "tags": clean_tags,
            "salience": clamped_salience,
            "created_at": now,
        }

    def link(
        self,
        *,
        source_id: str,
        target_id: str,
        link_type: str = "related_to",
        note: str = "",
    ) -> dict[str, str]:
        now = utc_now()
        self.db.execute(
            """
            INSERT OR REPLACE INTO memory_links (source_id, target_id, link_type, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (source_id, target_id, link_type, note, now),
        )
        return {
            "source_id": source_id,
            "target_id": target_id,
            "link_type": link_type,
            "note": note,
        }

    def recall(
        self,
        *,
        context: str,
        person_id: str = "user",
        n_results: int = 5,
        kind_filter: str | None = None,
        divergent: bool = False,
        temperature: float = 0.7,
    ) -> list[dict[str, Any]]:
        """Retrieve memories via Global Workspace winner-take-all competition.

        Normal mode balances relevance + novelty + prediction_error + salience - redundancy.
        Divergent mode boosts novelty and prediction_error to break tunnel vision and surface
        forgotten rejection criteria or non-obvious constraints.
        """
        if kind_filter:
            rows = self.db.fetchall(
                "SELECT * FROM memories WHERE person_id = ? AND kind = ? ORDER BY created_at DESC LIMIT 200",
                (person_id, kind_filter),
            )
        else:
            rows = self.db.fetchall(
                "SELECT * FROM memories WHERE person_id = ? ORDER BY created_at DESC LIMIT 200",
                (person_id,),
            )
        if not rows:
            return []

        ctx_terms = extract_terms(context)
        candidates: list[_Candidate] = []
        for r in rows:
            tags = from_json(r["tags_json"], [])
            terms = extract_terms(f"{r['content']} {r['kind']} {' '.join(tags)}")
            if ctx_terms and terms:
                overlap = len(ctx_terms & terms)
                # Recall-biased overlap so short queries still match rich rejection notes.
                relevance = overlap / max(1, min(len(ctx_terms), len(terms)))
            else:
                relevance = 0.0
            prediction_error = 1.0 - relevance
            activation_novelty = 1.0 / (1.0 + max(0, int(r["activation_count"])))
            novelty = 0.6 * activation_novelty + 0.4 * prediction_error
            salience = float(r["salience"])
            if r["kind"] in {"rejection_criterion", "mistake_pattern", "user_preference"}:
                salience = min(1.0, salience + 0.15)
            candidates.append(
                _Candidate(
                    row_id=r["id"],
                    kind=r["kind"],
                    content=r["content"],
                    tags=tags,
                    salience=salience,
                    activation_count=int(r["activation_count"]),
                    terms=terms,
                    relevance=relevance,
                    novelty=novelty,
                    prediction_error=prediction_error,
                )
            )

        temp = max(0.1, min(2.0, float(temperature)))
        selected: list[tuple[_Candidate, float]] = []
        remaining = candidates.copy()

        while remaining and len(selected) < max(1, n_results):
            best_cand: _Candidate | None = None
            best_score = -1e9
            for cand in remaining:
                redundancy = 0.0
                for chosen, _ in selected:
                    union = cand.terms | chosen.terms
                    if union:
                        redundancy = max(redundancy, len(cand.terms & chosen.terms) / len(union))
                if divergent:
                    # Break echo-chamber recall by rewarding surprising, high-salience constraints.
                    utility = (
                        0.20 * cand.relevance
                        + 0.35 * cand.novelty
                        + 0.25 * cand.prediction_error
                        + 0.20 * cand.salience
                        - 0.35 * redundancy
                    )
                else:
                    utility = (
                        0.45 * cand.relevance
                        + 0.20 * cand.novelty
                        + 0.15 * cand.prediction_error
                        + 0.20 * cand.salience
                        - 0.25 * redundancy
                    )
                score = utility / temp
                if score > best_score:
                    best_score = score
                    best_cand = cand
            if best_cand is None:
                break
            selected.append((best_cand, round(best_score, 4)))
            remaining.remove(best_cand)

        now = utc_now()
        results: list[dict[str, Any]] = []
        for cand, score in selected:
            self.db.execute(
                "UPDATE memories SET activation_count = activation_count + 1, last_accessed_at = ? WHERE id = ?",
                (now, cand.row_id),
            )
            results.append(
                {
                    "id": cand.row_id,
                    "kind": cand.kind,
                    "content": cand.content,
                    "tags": cand.tags,
                    "salience": round(cand.salience, 3),
                    "relevance": round(cand.relevance, 3),
                    "novelty": round(cand.novelty, 3),
                    "score": score,
                }
            )
        return results
