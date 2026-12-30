"""Theory of Mind (perspective-taking) and proposed-response anti-pattern auditor.

Non-sycophantic by design: models the user's implicit quality bar, dissatisfaction,
and continuation intent, then audits proposed responses/options against concrete
conversational failure modes (e.g., offering to abandon a broken artifact right
after the user rejects it).
"""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from .social import SocialStore, analyze_utterance_signals

ABANDONMENT_OPTION_PATTERNS: tuple[str, ...] = (
    "打ち切る",
    "このまま終わ",
    "このまま止め",
    "このままにす",
    "ここで終了",
    "諦め",
    "あきらめ",
    "やめますか",
    "止めますか",
    "keep as-is",
    "leave it as is",
    "stop here",
    "abandon",
    "call it quits",
    "give up",
)

CHECKLIST_VICTORY_PATTERNS: tuple[str, ...] = (
    "改善しました",
    "解消しました",
    "完璧です",
    "突破",
    "問題なく再現",
    "solved!",
    "completely fixed",
    "nailed it",
)

SYCOPHANTIC_PATTERNS: tuple[str, ...] = (
    "誠に申し訳ございませんでした",
    "深くお詫び申し上げます",
    "本当に本当に申し訳",
    "i am deeply sorry for everything",
    "please forgive me",
)


class MemoryReader(Protocol):
    """Minimal recall interface so humanity-core stays decoupled from humanity-memory."""

    def recall(
        self,
        *,
        context: str,
        person_id: str = "user",
        n_results: int = 5,
        kind_filter: str | None = None,
        divergent: bool = False,
        temperature: float = 0.7,
    ) -> list[dict[str, Any]]: ...


class AntiPatternFlag(BaseModel):
    code: str
    severity: str  # "high" | "medium"
    matched: list[str] = Field(default_factory=list)
    explanation: str
    correction: str


class ToMResult(BaseModel):
    person_id: str
    interaction_phase: str
    inferred_user_state: str
    inferred_implicit_goal: str
    non_negotiables: list[str] = Field(default_factory=list)
    relevant_memories: list[dict[str, Any]] = Field(default_factory=list)
    disallowed_moves: list[str] = Field(default_factory=list)
    anti_pattern_flags: list[AntiPatternFlag] = Field(default_factory=list)
    response_ok: bool
    perspective_guidance: list[str] = Field(default_factory=list)


def audit_proposed_output(
    *,
    proposed_response: str,
    proposed_options: list[str],
    dissatisfaction_level: float,
    explicit_abort_requested: bool,
    has_open_commitments: bool,
    tunnel_vision_flagged: bool,
    has_unverified_review: bool = False,
) -> list[AntiPatternFlag]:
    """Check a draft response or option list for classic agentic social failures."""
    flags: list[AntiPatternFlag] = []
    combined_options = "\n".join(proposed_options)
    full_text = f"{proposed_response}\n{combined_options}".strip()
    lowered = full_text.lower()

    if not full_text:
        return flags

    # 1. Premature abandonment / "should we stop here?" after dissatisfaction or while open loop exists.
    if (dissatisfaction_level >= 0.35 or has_open_commitments) and not explicit_abort_requested:
        hits = [p for p in ABANDONMENT_OPTION_PATTERNS if p.lower() in lowered]
        if hits:
            flags.append(
                AntiPatternFlag(
                    code="premature_abandonment_option",
                    severity="high",
                    matched=hits,
                    explanation=(
                        "The user did not ask to abandon the task; offering to stop/keep a "
                        "rejected output misreads dissatisfaction as an abort request."
                    ),
                    correction=(
                        "Remove the 'stop/abandon as-is' option. Assume continuation toward the "
                        "real goal; if a heavy operation needs confirmation, ask whether to run "
                        "the next fix as designed or adjust parameters first."
                    ),
                )
            )

    # 2. Premature victory / checklist-only claim when dissatisfaction or unverified review exists.
    if dissatisfaction_level >= 0.35 or tunnel_vision_flagged or has_unverified_review:
        hits = [p for p in CHECKLIST_VICTORY_PATTERNS if p.lower() in lowered]
        if hits:
            flags.append(
                AntiPatternFlag(
                    code="premature_victory_claim",
                    severity="high" if has_unverified_review else "medium",
                    matched=hits,
                    explanation=(
                        "Declaring victory while an active review is unverified or the user "
                        "flagged a holistic gap signals tunnel vision."
                    ),
                    correction=(
                        "State concrete observed gaps alongside improvements, and run a blind "
                        "refutation check against non-hypothesis criteria before claiming success."
                    ),
                )
            )

    # 3. Excessive sycophancy that substitutes groveling for concrete technical ownership.
    syc_hits = [p for p in SYCOPHANTIC_PATTERNS if p.lower() in lowered]
    if syc_hits:
        flags.append(
            AntiPatternFlag(
                code="sycophantic_groveling",
                severity="medium",
                matched=syc_hits,
                explanation="Excessive groveling obscures root-cause diagnosis and wastes the user's time.",
                correction="Acknowledge the specific miss concisely in 1 sentence, then present evidence and the concrete fix.",
            )
        )

    return flags


class TheoryOfMindEngine:
    """Perspective-taking engine backed by SocialStore and optional MemoryReader."""

    def __init__(self, social: SocialStore, memory: MemoryReader | None = None) -> None:
        self.social = social
        self.memory = memory

    def check(
        self,
        *,
        situation: str,
        person_id: str = "user",
        conversation_id: str = "",
        proposed_response: str = "",
        proposed_options: list[str] | None = None,
        has_unverified_review: bool = False,
    ) -> ToMResult:
        state = self.social.get_social_state(
            person_id=person_id,
            conversation_id=conversation_id,
        )
        person = self.social.get_person(person_id)
        sit_signals = analyze_utterance_signals(situation)

        # Combine stored state with the immediate situation text (in case ingest_turn wasn't called yet).
        dissatisfaction = max(state.dissatisfaction_level, float(sit_signals["dissatisfaction"]))
        explicit_abort = state.explicit_abort_requested or bool(sit_signals["explicit_abort"])
        tunnel_flagged = state.tunnel_vision_flagged or bool(sit_signals["tunnel_vision_critique"])

        non_negotiables: list[str] = []
        if person:
            non_negotiables.extend(person.boundaries)
            non_negotiables.extend(person.preferences)
        for cmt in state.open_commitments:
            non_negotiables.extend(cmt.get("non_negotiables", []))
        non_negotiables = list(dict.fromkeys(non_negotiables))[:10]

        recalled_memories: list[dict[str, Any]] = []
        if self.memory is not None:
            recalled = self.memory.recall(
                context=f"{person_id} {situation}",
                person_id=person_id,
                n_results=4,
            )
            recalled_memories = [
                {
                    "id": item["id"],
                    "kind": item["kind"],
                    "content": item["content"],
                    "score": item["score"],
                }
                for item in recalled
            ]

        if explicit_abort:
            user_state = "User explicitly requested to stop or cancel the current effort."
            implicit_goal = (
                "Cleanly halt running work, preserve files, and avoid unwanted side effects."
            )
            phase = "abort_requested"
        elif dissatisfaction >= 0.35 and tunnel_flagged:
            user_state = (
                "User is dissatisfied because the output fails their holistic quality bar "
                "and suspects the agent only checked narrow surface symbols."
            )
            implicit_goal = (
                "Drop local hypothesis pride, inspect holistically against ground truth, "
                "identify the real root cause, and fix it until the whole artifact passes."
            )
            phase = "dissatisfied_fix_expected"
        elif dissatisfaction >= 0.35:
            user_state = (
                "User rejected the current output or direction and expects corrective action."
            )
            implicit_goal = (
                "Do not offer to abandon the task; own what failed with concrete evidence "
                "and drive the next corrective iteration."
            )
            phase = "dissatisfied_fix_expected"
        elif state.open_commitments:
            user_state = "User is actively collaborating toward open commitment(s)."
            implicit_goal = f"Deliver verified completion of: {state.open_commitments[0]['title']}"
            phase = state.interaction_phase
        else:
            user_state = "User is exploring or giving a fresh instruction."
            implicit_goal = "Understand intent accurately and verify results before reporting done."
            phase = state.interaction_phase

        disallowed = list(state.disallowed_moves)
        if dissatisfaction >= 0.35 and not explicit_abort and "offer_abandonment" not in disallowed:
            disallowed.append("offer_abandonment")
        if tunnel_flagged and "checklist_only_defense" not in disallowed:
            disallowed.append("checklist_only_defense")

        flags = audit_proposed_output(
            proposed_response=proposed_response,
            proposed_options=proposed_options or [],
            dissatisfaction_level=dissatisfaction,
            explicit_abort_requested=explicit_abort,
            has_open_commitments=bool(state.open_commitments),
            tunnel_vision_flagged=tunnel_flagged,
            has_unverified_review=has_unverified_review,
        )

        guidance = [
            "Swap perspectives: ask how the user—who cares about the whole result, not your local hypothesis—sees this right now.",
        ]
        if non_negotiables:
            guidance.append(
                f"Check every non-negotiable criterion: {'; '.join(non_negotiables[:4])}"
            )
        if dissatisfaction >= 0.35 and not explicit_abort:
            guidance.append(
                "Treat dissatisfaction as a demand to fix, NOT an invitation to quit. Never ask 'should we stop here?'."
            )
        if tunnel_flagged:
            guidance.append(
                "Strip away surface checklist features and inspect holistic identity, geometry, and regressions."
            )
        if recalled_memories:
            guidance.append(
                f"Honor recalled preference/rejection memory: {recalled_memories[0]['content']}"
            )

        return ToMResult(
            person_id=person_id,
            interaction_phase=phase,
            inferred_user_state=user_state,
            inferred_implicit_goal=implicit_goal,
            non_negotiables=non_negotiables,
            relevant_memories=recalled_memories,
            disallowed_moves=disallowed,
            anti_pattern_flags=flags,
            response_ok=not any(f.severity == "high" for f in flags),
            perspective_guidance=guidance,
        )
