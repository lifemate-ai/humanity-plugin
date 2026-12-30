"""Social state, collaborative pragmatics, commitments, and person models.

Designed specifically for collaborative engineering and creative work rather than
generic chitchat: distinguishes dissatisfaction demanding a fix from an explicit
request to abort, tracks active commitments/open loops, and persists user working
preferences and non-negotiable quality criteria.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from .storage import HumanityDB, from_json, new_id, to_json, utc_now

# Dissatisfaction / quality rejection signals (JA + EN).
DISSATISFACTION_PATTERNS: tuple[str, ...] = (
    "あかん",
    "だめ",
    "ダメ",
    "駄目",
    "違う",
    "ちがう",
    "別人",
    "崩れ",
    "おかしい",
    "やり直",
    "やりなお",
    "いい加減",
    "手抜き",
    "見えてない",
    "見てない",
    "失敗",
    "しっぱい",
    "納得でき",
    "不満足",
    "なんだこれ",
    "クソ",
    "ゴミ",
    "全然",
    "なってない",
    "wrong",
    "not right",
    "doesn't match",
    "does not match",
    "completely different",
    "broken",
    "failed",
    "redo",
    "start over",
    "terrible",
    "unacceptable",
    "still bad",
    "not good enough",
    "missed the point",
)

# Explicit abort / cancellation signals (only when the user truly wants to stop the task).
EXPLICIT_ABORT_PATTERNS: tuple[str, ...] = (
    "もうやめよう",
    "今日はやめ",
    "完全に中止",
    "プロジェクト中止",
    "破棄して",
    "取り下げ",
    "キャンセルして",
    "やめておこう",
    "abort this task",
    "cancel the project",
    "give up on this",
    "drop this completely",
    "never mind, stop",
    "let's abandon",
)

# Approval / completion signals.
APPROVAL_PATTERNS: tuple[str, ...] = (
    "合格",
    "完璧",
    "バッチリ",
    "これでok",
    "これでオッケー",
    "ありがとう、完了",
    "問題ない",
    "looks great",
    "lgtm",
    "approved",
    "ship it",
    "perfect",
)

# Signals that the user noticed narrow/checklist-only evaluation.
TUNNEL_VISION_CRITIQUE_PATTERNS: tuple[str, ...] = (
    "全体",
    "特徴しか",
    "記号",
    "表面",
    "本質",
    "ちゃんと見",
    "厳しく見",
    "甘く",
    "顔が違う",
    "顔がどうも違う",
    "キャラ変わ",
    "only looking at",
    "surface level",
    "missed the big picture",
    "tunnel vision",
    "checklist",
)

# Stress / fatigue / friction signals.
FRICTION_PATTERNS: tuple[str, ...] = (
    "疲れ",
    "しんど",
    "イライラ",
    "何回言",
    "また同じ",
    "繰り返し",
    "舐め",
    "なめ",
    "tired",
    "frustrated",
    "again?",
    "same mistake",
    "how many times",
)


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _match_patterns(text: str, patterns: tuple[str, ...]) -> list[str]:
    lowered = text.lower()
    return [pat for pat in patterns if pat.lower() in lowered]


def analyze_utterance_signals(text: str) -> dict[str, Any]:
    """Deterministically extract collaborative pragmatic signals from one utterance."""
    cleaned = text.strip()
    dissatisfaction_hits = _match_patterns(cleaned, DISSATISFACTION_PATTERNS)
    abort_hits = _match_patterns(cleaned, EXPLICIT_ABORT_PATTERNS)
    approval_hits = _match_patterns(cleaned, APPROVAL_PATTERNS)
    tunnel_hits = _match_patterns(cleaned, TUNNEL_VISION_CRITIQUE_PATTERNS)
    friction_hits = _match_patterns(cleaned, FRICTION_PATTERNS)
    has_question = bool(re.search(r"[?？]|どうおもう|なんで|なぜ|どうして", cleaned))

    dissatisfaction = clamp01(len(dissatisfaction_hits) * 0.45 + len(friction_hits) * 0.25)
    friction = clamp01(len(friction_hits) * 0.45 + len(dissatisfaction_hits) * 0.15)
    tunnel_critique = len(tunnel_hits) > 0
    explicit_abort = len(abort_hits) > 0 and not (
        "ストップしろなんて" in cleaned
        or "やめるなんて" in cleaned
        or "not asking to stop" in cleaned.lower()
    )
    approval = clamp01(len(approval_hits) * 0.5) if not dissatisfaction_hits else 0.0

    return {
        "dissatisfaction": round(dissatisfaction, 3),
        "friction": round(friction, 3),
        "approval": round(approval, 3),
        "explicit_abort": explicit_abort,
        "tunnel_vision_critique": tunnel_critique,
        "has_question": has_question,
        "matched": {
            "dissatisfaction": dissatisfaction_hits,
            "explicit_abort": abort_hits,
            "approval": approval_hits,
            "tunnel_vision_critique": tunnel_hits,
            "friction": friction_hits,
        },
    }


class Commitment(BaseModel):
    id: str
    person_id: str
    conversation_id: str = ""
    title: str
    goal: str
    criteria: list[str] = Field(default_factory=list)
    non_negotiables: list[str] = Field(default_factory=list)
    status: str = "open"
    priority: int = 1
    resolution_note: str = ""
    created_at: str
    updated_at: str


class PersonModel(BaseModel):
    person_id: str
    canonical_name: str
    role: str = "collaborator"
    preferences: list[str] = Field(default_factory=list)
    boundaries: list[str] = Field(default_factory=list)
    notes: str = ""
    updated_at: str


class SocialState(BaseModel):
    person_id: str
    conversation_id: str = ""
    interaction_phase: str
    dissatisfaction_level: float
    friction_level: float
    explicit_abort_requested: bool
    tunnel_vision_flagged: bool
    continuation_expected: bool
    open_commitments_count: int
    open_commitments: list[dict[str, Any]] = Field(default_factory=list)
    disallowed_moves: list[str] = Field(default_factory=list)
    recommended_stance: str
    evidence: list[str] = Field(default_factory=list)


class SocialStore:
    """Persistent social state, commitments, and person models."""

    def __init__(self, db: HumanityDB) -> None:
        self.db = db

    def ingest_turn(
        self,
        *,
        speaker: str,
        text: str,
        person_id: str = "user",
        conversation_id: str = "",
    ) -> dict[str, Any]:
        event_id = new_id("evt")
        now = utc_now()
        signals = analyze_utterance_signals(text) if speaker == "human" else {}
        self.db.execute(
            """
            INSERT INTO social_events (id, conversation_id, person_id, speaker, text, signals_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (event_id, conversation_id, person_id, speaker, text, to_json(signals), now),
        )
        return {
            "event_id": event_id,
            "person_id": person_id,
            "conversation_id": conversation_id,
            "speaker": speaker,
            "signals": signals,
            "created_at": now,
        }

    def upsert_person(
        self,
        *,
        person_id: str,
        canonical_name: str,
        role: str = "collaborator",
        preferences: list[str] | None = None,
        boundaries: list[str] | None = None,
        notes: str | None = None,
        merge: bool = True,
    ) -> PersonModel:
        existing = self.get_person(person_id)
        now = utc_now()
        if existing and merge:
            merged_prefs = list(dict.fromkeys([*existing.preferences, *(preferences or [])]))
            merged_bounds = list(dict.fromkeys([*existing.boundaries, *(boundaries or [])]))
            final_notes = notes if notes is not None else existing.notes
        else:
            merged_prefs = list(dict.fromkeys(preferences or []))
            merged_bounds = list(dict.fromkeys(boundaries or []))
            final_notes = notes or ""

        self.db.execute(
            """
            INSERT INTO persons (person_id, canonical_name, role, preferences_json, boundaries_json, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(person_id) DO UPDATE SET
                canonical_name = excluded.canonical_name,
                role = excluded.role,
                preferences_json = excluded.preferences_json,
                boundaries_json = excluded.boundaries_json,
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (
                person_id,
                canonical_name,
                role,
                to_json(merged_prefs),
                to_json(merged_bounds),
                final_notes,
                now,
            ),
        )
        return PersonModel(
            person_id=person_id,
            canonical_name=canonical_name,
            role=role,
            preferences=merged_prefs,
            boundaries=merged_bounds,
            notes=final_notes,
            updated_at=now,
        )

    def get_person(self, person_id: str) -> PersonModel | None:
        row = self.db.fetchone("SELECT * FROM persons WHERE person_id = ?", (person_id,))
        if row is None:
            return None
        return PersonModel(
            person_id=row["person_id"],
            canonical_name=row["canonical_name"],
            role=row["role"],
            preferences=from_json(row["preferences_json"], []),
            boundaries=from_json(row["boundaries_json"], []),
            notes=row["notes"],
            updated_at=row["updated_at"],
        )

    def create_commitment(
        self,
        *,
        title: str,
        goal: str,
        criteria: list[str] | None = None,
        non_negotiables: list[str] | None = None,
        person_id: str = "user",
        conversation_id: str = "",
        priority: int = 1,
    ) -> Commitment:
        cid = new_id("cmt")
        now = utc_now()
        c_list = list(dict.fromkeys(criteria or []))
        nn_list = list(dict.fromkeys(non_negotiables or []))
        self.db.execute(
            """
            INSERT INTO commitments (
                id, person_id, conversation_id, title, goal,
                criteria_json, non_negotiables_json, status, priority,
                resolution_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, '', ?, ?)
            """,
            (
                cid,
                person_id,
                conversation_id,
                title,
                goal,
                to_json(c_list),
                to_json(nn_list),
                priority,
                now,
                now,
            ),
        )
        return Commitment(
            id=cid,
            person_id=person_id,
            conversation_id=conversation_id,
            title=title,
            goal=goal,
            criteria=c_list,
            non_negotiables=nn_list,
            status="open",
            priority=priority,
            resolution_note="",
            created_at=now,
            updated_at=now,
        )

    def complete_commitment(
        self,
        commitment_id: str,
        *,
        status: str = "completed",
        resolution_note: str = "",
    ) -> Commitment:
        if status not in {"completed", "abandoned", "open"}:
            raise ValueError(f"Unsupported commitment status: {status}")
        now = utc_now()
        self.db.execute(
            """
            UPDATE commitments
            SET status = ?, resolution_note = ?, updated_at = ?
            WHERE id = ?
            """,
            (status, resolution_note, now, commitment_id),
        )
        row = self.db.fetchone("SELECT * FROM commitments WHERE id = ?", (commitment_id,))
        if row is None:
            raise KeyError(f"Unknown commitment_id: {commitment_id}")
        return self._row_to_commitment(row)

    def list_commitments(
        self,
        *,
        person_id: str = "user",
        status: str | None = "open",
        conversation_id: str | None = None,
    ) -> list[Commitment]:
        clauses = ["person_id = ?"]
        params: list[Any] = [person_id]
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if conversation_id:
            clauses.append("(conversation_id = ? OR conversation_id = '')")
            params.append(conversation_id)
        sql = f"SELECT * FROM commitments WHERE {' AND '.join(clauses)} ORDER BY priority ASC, updated_at DESC"
        return [self._row_to_commitment(r) for r in self.db.fetchall(sql, tuple(params))]

    def recent_events(
        self,
        *,
        person_id: str = "user",
        conversation_id: str | None = None,
        window_seconds: int = 1800,
        limit: int = 12,
    ) -> list[dict[str, Any]]:
        cutoff = (datetime.now(UTC) - timedelta(seconds=max(60, window_seconds))).isoformat()
        if conversation_id:
            rows = self.db.fetchall(
                """
                SELECT * FROM social_events
                WHERE person_id = ? AND (conversation_id = ? OR conversation_id = '') AND created_at >= ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (person_id, conversation_id, cutoff, limit),
            )
        else:
            rows = self.db.fetchall(
                """
                SELECT * FROM social_events
                WHERE person_id = ? AND created_at >= ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (person_id, cutoff, limit),
            )
        return [
            {
                "id": r["id"],
                "conversation_id": r["conversation_id"],
                "speaker": r["speaker"],
                "text": r["text"],
                "signals": from_json(r["signals_json"], {}),
                "created_at": r["created_at"],
            }
            for r in reversed(rows)
        ]

    def get_social_state(
        self,
        *,
        person_id: str = "user",
        conversation_id: str = "",
        window_seconds: int = 1800,
    ) -> SocialState:
        events = self.recent_events(
            person_id=person_id,
            conversation_id=conversation_id or None,
            window_seconds=window_seconds,
            limit=12,
        )
        human_events = [e for e in events if e["speaker"] == "human"]
        open_loops = self.list_commitments(
            person_id=person_id,
            status="open",
            conversation_id=conversation_id or None,
        )

        # Weight the latest human utterances most heavily so stale friction decays naturally.
        latest = human_events[-1] if human_events else None
        recent_slice = human_events[-3:]
        dissat_vals = [float(e["signals"].get("dissatisfaction", 0.0)) for e in recent_slice]
        fric_vals = [float(e["signals"].get("friction", 0.0)) for e in recent_slice]
        latest_dissat = float(latest["signals"].get("dissatisfaction", 0.0)) if latest else 0.0
        latest_approval = float(latest["signals"].get("approval", 0.0)) if latest else 0.0

        dissatisfaction = clamp01(
            max(latest_dissat, sum(dissat_vals) / max(1, len(dissat_vals)) * 0.85)
        )
        if latest_approval >= 0.5 and latest_dissat == 0.0:
            dissatisfaction = 0.0
        friction = clamp01(max(fric_vals) if fric_vals else 0.0)
        explicit_abort = bool(latest["signals"].get("explicit_abort", False)) if latest else False
        tunnel_flagged = any(
            bool(e["signals"].get("tunnel_vision_critique", False)) for e in recent_slice
        )

        evidence: list[str] = []
        if latest:
            matched = latest["signals"].get("matched", {})
            for key in (
                "dissatisfaction",
                "friction",
                "tunnel_vision_critique",
                "explicit_abort",
                "approval",
            ):
                hits = matched.get(key) or []
                if hits:
                    evidence.append(f"{key}: {', '.join(hits[:4])}")
        if open_loops:
            evidence.append(f"open_commitments: {len(open_loops)}")

        continuation_expected = (bool(open_loops) or dissatisfaction >= 0.35) and not explicit_abort
        if explicit_abort:
            phase = "abort_requested"
            disallowed = ["keep_running_without_consent"]
            stance = "Confirm clean stop/cleanup and preserve current work safely."
        elif dissatisfaction >= 0.35:
            phase = "dissatisfied_fix_expected"
            disallowed = [
                "offer_abandonment",
                "declare_done",
                "checklist_only_defense",
                "sycophantic_groveling",
            ]
            stance = (
                "Own the gap directly without excuses, diagnose the concrete root cause, "
                "and propose or execute the fix toward the user's real quality bar."
            )
        elif tunnel_flagged:
            phase = "holistic_review_demanded"
            disallowed = ["checklist_only_defense", "offer_abandonment"]
            stance = (
                "Step back from local hypothesis metrics; inspect holistically against "
                "reference ground truth and non-negotiables."
            )
        elif open_loops:
            phase = "active_collaboration"
            disallowed = ["offer_abandonment"]
            stance = "Continue driving open commitments to verified completion."
        else:
            phase = "steady"
            disallowed = []
            stance = "Collaborate concisely and verify before reporting done."

        return SocialState(
            person_id=person_id,
            conversation_id=conversation_id,
            interaction_phase=phase,
            dissatisfaction_level=round(dissatisfaction, 3),
            friction_level=round(friction, 3),
            explicit_abort_requested=explicit_abort,
            tunnel_vision_flagged=tunnel_flagged,
            continuation_expected=continuation_expected,
            open_commitments_count=len(open_loops),
            open_commitments=[
                {
                    "id": c.id,
                    "title": c.title,
                    "goal": c.goal,
                    "non_negotiables": c.non_negotiables,
                    "priority": c.priority,
                }
                for c in open_loops[:5]
            ],
            disallowed_moves=disallowed,
            recommended_stance=stance,
            evidence=evidence,
        )

    @staticmethod
    def _row_to_commitment(row: Any) -> Commitment:
        return Commitment(
            id=row["id"],
            person_id=row["person_id"],
            conversation_id=row["conversation_id"],
            title=row["title"],
            goal=row["goal"],
            criteria=from_json(row["criteria_json"], []),
            non_negotiables=from_json(row["non_negotiables_json"], []),
            status=row["status"],
            priority=row["priority"],
            resolution_note=row["resolution_note"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
