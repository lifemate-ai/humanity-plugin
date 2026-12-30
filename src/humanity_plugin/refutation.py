"""Anti-tunnel-vision review loop and blind refutation gate.

Inspired by embodied-codex's latent-loop-mcp (adaptive halting with contradictions
and unresolved subgoals) and recursive-context-mcp (bounded context-stripped
sub-queries), closing the "self-reported confidence" loophole:

An agent CANNOT receive PASS_TO_REPORT merely by claiming its local fix worked.
It must first run an orthogonal/blind refutation check on axes OTHER than its
claimed fix, and resolve all high-severity contradictions.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .storage import HumanityDB, from_json, new_id, to_json, utc_now

DEFAULT_ORTHOGONAL_AXES: tuple[str, ...] = (
    "holistic_identity_or_intent",
    "regressions_outside_fix_target",
    "non_negotiable_user_criteria",
)


class RefutationFinding(BaseModel):
    axis: str
    severity: str  # "high" | "medium" | "low" | "clear"
    finding: str
    evidence: str = ""
    source: str = "blind_refutation"  # "blind_refutation" | "metric_tool" | "self_audit"
    resolved: bool = False
    created_at: str = Field(default_factory=utc_now)


class ReviewState(BaseModel):
    id: str
    conversation_id: str = ""
    commitment_id: str = ""
    target_summary: str
    claimed_fixes: list[str] = Field(default_factory=list)
    required_axes: list[str] = Field(default_factory=list)
    checked_axes: list[str] = Field(default_factory=list)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    refutations: list[dict[str, Any]] = Field(default_factory=list)
    iteration: int = 0
    no_progress_streak: int = 0
    status: str = "open"
    created_at: str
    updated_at: str


class ReadinessDecision(BaseModel):
    review_id: str
    decision: str  # "PASS_TO_REPORT" | "REQUIRE_REFUTATION" | "HOLD_AND_FIX" | "ESCALATE_WITH_PLAN"
    reason: str
    missing_axes: list[str] = Field(default_factory=list)
    open_high_contradictions: list[dict[str, Any]] = Field(default_factory=list)
    open_medium_contradictions: list[dict[str, Any]] = Field(default_factory=list)
    overthinking_detected: bool = False
    next_action: str


class RefutationEngine:
    """Persistent verification loop enforcing blind refutation before declaring done."""

    def __init__(self, db: HumanityDB, overthinking_patience: int = 2) -> None:
        self.db = db
        self.overthinking_patience = max(1, overthinking_patience)

    def start_review(
        self,
        *,
        target_summary: str,
        claimed_fixes: list[str],
        required_axes: list[str] | None = None,
        conversation_id: str = "",
        commitment_id: str = "",
    ) -> ReviewState:
        rid = new_id("rev")
        now = utc_now()
        fixes = [f.strip() for f in claimed_fixes if f.strip()]
        axes = list(dict.fromkeys([*(required_axes or []), *DEFAULT_ORTHOGONAL_AXES]))
        self.db.execute(
            """
            INSERT INTO reviews (
                id, conversation_id, commitment_id, target_summary,
                claimed_fixes_json, required_axes_json, checked_axes_json,
                contradictions_json, refutations_json, iteration,
                no_progress_streak, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, '[]', '[]', '[]', 0, 0, 'open', ?, ?)
            """,
            (
                rid,
                conversation_id,
                commitment_id,
                target_summary,
                to_json(fixes),
                to_json(axes),
                now,
                now,
            ),
        )
        return self.get_review(rid)

    def get_review(self, review_id: str) -> ReviewState:
        row = self.db.fetchone("SELECT * FROM reviews WHERE id = ?", (review_id,))
        if row is None:
            raise KeyError(f"Unknown review_id: {review_id}")
        return self._row_to_review(row)

    def latest_open_review(self, conversation_id: str = "") -> ReviewState | None:
        if conversation_id:
            row = self.db.fetchone(
                """
                SELECT * FROM reviews
                WHERE status = 'open' AND (conversation_id = ? OR conversation_id = '')
                ORDER BY updated_at DESC LIMIT 1
                """,
                (conversation_id,),
            )
        else:
            row = self.db.fetchone(
                "SELECT * FROM reviews WHERE status = 'open' ORDER BY updated_at DESC LIMIT 1"
            )
        return self._row_to_review(row) if row is not None else None

    def prepare_blind_refutation_packet(
        self,
        *,
        review_id: str,
        reference_artifacts: list[str] | None = None,
        candidate_artifacts: list[str] | None = None,
        non_negotiables: list[str] | None = None,
    ) -> dict[str, Any]:
        """Build a context-stripped adversarial packet (no sunk-cost narrative).

        Explicitly omits the agent's hypothesis history and claimed fixes so a blind
        critic subagent (or a clean second pass) inspects the artifacts solely against
        ground truth and orthogonal failure axes.
        """
        review = self.get_review(review_id)
        unchecked = [a for a in review.required_axes if a not in review.checked_axes]
        axes_to_attack = unchecked or review.required_axes

        prompt_lines = [
            "BLIND REFUTATION AUDIT (context-stripped; ignore any prior optimism or sunk effort).",
            f"Target under review: {review.target_summary}",
            "",
            "Ground-truth / reference artifacts:",
            *(
                [f"- {p}" for p in (reference_artifacts or [])]
                or ["- (none provided — compare against original user specification)"]
            ),
            "",
            "Candidate artifacts to critique:",
            *(
                [f"- {p}" for p in (candidate_artifacts or [])]
                or ["- (inspect current deliverable directly)"]
            ),
            "",
            "Non-negotiable user criteria:",
            *(
                [f"- {c}" for c in (non_negotiables or [])]
                or ["- Holistic match to original intent, no regressions"]
            ),
            "",
            "Mandatory adversarial axes to attack (strip away superficial checklist symbols):",
            *[f"- {axis}" for axis in axes_to_attack],
            "",
            "Instructions:",
            "1. Do NOT look for reasons this succeeded. Actively hunt for ways it FAILS, feels off, or regressed.",
            "2. For visual/character work: mentally mask surface tags (hair color, clips, colors) and compare core geometry, proportions, eye size/placement, expression, and style directly against references.",
            "3. For code/engineering work: check edge cases, silent regressions outside the touched file, and whether the user's real end-to-end goal is met.",
            "4. Report at least 1 concrete finding per axis (use severity='clear' ONLY with explicit evidence of why no mismatch exists).",
        ]

        return {
            "review_id": review.id,
            "axes_to_attack": axes_to_attack,
            "omitted_bias_fields": ["claimed_fixes", "training_effort", "prior_hypothesis"],
            "blind_critic_prompt": "\n".join(prompt_lines),
            "record_instructions": (
                "Pass each axis result to humanity_record_refutation(review_id=..., findings=[...]) "
                "with source='blind_refutation' or 'metric_tool'."
            ),
        }

    def record_refutation(
        self,
        *,
        review_id: str,
        findings: list[dict[str, Any]],
        resolve_axes: list[str] | None = None,
    ) -> ReadinessDecision:
        review = self.get_review(review_id)
        checked = list(review.checked_axes)
        refutations = list(review.refutations)
        contradictions = list(review.contradictions)

        prev_open_high = sum(
            1
            for c in contradictions
            if not c.get("resolved", False) and c.get("severity") == "high"
        )

        # Optionally mark specific axes' previous contradictions as resolved after a new fix iteration.
        resolved_set = set(resolve_axes or [])
        if resolved_set:
            for item in contradictions:
                if item.get("axis") in resolved_set:
                    item["resolved"] = True

        for raw in findings:
            item = RefutationFinding(
                axis=str(raw.get("axis", "general")).strip() or "general",
                severity=str(raw.get("severity", "medium")).strip().lower(),
                finding=str(raw.get("finding", "")).strip(),
                evidence=str(raw.get("evidence", "")).strip(),
                source=str(raw.get("source", "blind_refutation")).strip() or "blind_refutation",
                resolved=bool(raw.get("resolved", False)),
            )
            if item.severity not in {"high", "medium", "low", "clear"}:
                item.severity = "medium"
            if item.axis not in checked:
                checked.append(item.axis)
            dumped = item.model_dump(mode="json")
            refutations.append(dumped)
            if item.severity in {"high", "medium"} and not item.resolved:
                contradictions.append(dumped)

        new_open_high = sum(
            1
            for c in contradictions
            if not c.get("resolved", False) and c.get("severity") == "high"
        )
        iteration = review.iteration + 1
        no_progress = (
            review.no_progress_streak + 1
            if (new_open_high > 0 and new_open_high >= prev_open_high)
            else 0
        )

        now = utc_now()
        self.db.execute(
            """
            UPDATE reviews
            SET checked_axes_json = ?,
                contradictions_json = ?,
                refutations_json = ?,
                iteration = ?,
                no_progress_streak = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                to_json(checked),
                to_json(contradictions),
                to_json(refutations),
                iteration,
                no_progress,
                now,
                review_id,
            ),
        )
        return self.evaluate_readiness(review_id)

    def evaluate_readiness(
        self, review_id: str, *, close_on_pass: bool = False
    ) -> ReadinessDecision:
        review = self.get_review(review_id)
        missing_axes = [a for a in review.required_axes if a not in review.checked_axes]
        open_high = [
            c
            for c in review.contradictions
            if not c.get("resolved", False) and c.get("severity") == "high"
        ]
        open_med = [
            c
            for c in review.contradictions
            if not c.get("resolved", False) and c.get("severity") == "medium"
        ]

        # Enforce that at least one independent/blind or metric-backed refutation ran (not pure self-report).
        has_independent_refutation = any(
            r.get("source") in {"blind_refutation", "metric_tool"} for r in review.refutations
        )

        if missing_axes or not has_independent_refutation:
            why = []
            if missing_axes:
                why.append(f"Unchecked orthogonal axes: {', '.join(missing_axes)}")
            if not has_independent_refutation:
                why.append("No blind_refutation or metric_tool audit recorded yet")
            return ReadinessDecision(
                review_id=review.id,
                decision="REQUIRE_REFUTATION",
                reason="; ".join(why) + ".",
                missing_axes=missing_axes,
                open_high_contradictions=open_high,
                open_medium_contradictions=open_med,
                overthinking_detected=False,
                next_action=(
                    "Call humanity_prepare_blind_refutation, run the blind critic / independent "
                    "measurement without prior optimism, and record findings before reporting."
                ),
            )

        if open_high:
            if review.no_progress_streak >= self.overthinking_patience:
                return ReadinessDecision(
                    review_id=review.id,
                    decision="ESCALATE_WITH_PLAN",
                    reason=(
                        f"{len(open_high)} high-severity contradiction(s) persisted across "
                        f"{review.no_progress_streak} consecutive refutation iterations."
                    ),
                    missing_axes=[],
                    open_high_contradictions=open_high,
                    open_medium_contradictions=open_med,
                    overthinking_detected=True,
                    next_action=(
                        "Report the honest FAIL clearly to the user with concrete root-cause "
                        "evidence and a redesigned fix plan (do NOT declare success and do NOT "
                        "offer to abandon as-is)."
                    ),
                )
            return ReadinessDecision(
                review_id=review.id,
                decision="HOLD_AND_FIX",
                reason=f"{len(open_high)} unresolved high-severity contradiction(s) found.",
                missing_axes=[],
                open_high_contradictions=open_high,
                open_medium_contradictions=open_med,
                overthinking_detected=False,
                next_action=(
                    "Do NOT claim success. Fix the high-severity contradiction(s), then re-run "
                    "blind refutation and resolve the affected axes."
                ),
            )

        if close_on_pass:
            self.db.execute(
                "UPDATE reviews SET status = 'passed', updated_at = ? WHERE id = ?",
                (utc_now(), review_id),
            )

        note = (
            f" Note {len(open_med)} medium caveat(s) transparently in your report."
            if open_med
            else ""
        )
        return ReadinessDecision(
            review_id=review.id,
            decision="PASS_TO_REPORT",
            reason="All required orthogonal axes passed independent refutation with zero high contradictions.",
            missing_axes=[],
            open_high_contradictions=[],
            open_medium_contradictions=open_med,
            overthinking_detected=False,
            next_action=f"Safe to report results concisely with evidence.{note}",
        )

    def close_review(self, review_id: str, status: str = "closed") -> ReviewState:
        self.db.execute(
            "UPDATE reviews SET status = ?, updated_at = ? WHERE id = ?",
            (status, utc_now(), review_id),
        )
        return self.get_review(review_id)

    @staticmethod
    def _row_to_review(row: Any) -> ReviewState:
        return ReviewState(
            id=row["id"],
            conversation_id=row["conversation_id"],
            commitment_id=row["commitment_id"],
            target_summary=row["target_summary"],
            claimed_fixes=from_json(row["claimed_fixes_json"], []),
            required_axes=from_json(row["required_axes_json"], []),
            checked_axes=from_json(row["checked_axes_json"], []),
            contradictions=from_json(row["contradictions_json"], []),
            refutations=from_json(row["refutations_json"], []),
            iteration=row["iteration"],
            no_progress_streak=row["no_progress_streak"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
