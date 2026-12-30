"""MCP server exposing the humanity-plugin cognitive/social tool surface."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:  # pragma: no cover - compatibility with mcp<2
    from mcp.server.fastmcp import FastMCP as _MCPServer  # type: ignore[no-redef]

from humanity_core.config import HumanityConfig
from humanity_core.runtime import HumanityRuntime

INSTRUCTIONS = (
    "humanity-plugin is your collaborative social intelligence, Theory of Mind, and "
    "anti-tunnel-vision refutation layer. Use it to track the user's real goal and "
    "non-negotiables, audit draft replies/options when the user is dissatisfied (never "
    "offer to abandon a rejected artifact unless explicitly told to stop), and run a "
    "context-stripped blind refutation pass before declaring success."
)


@lru_cache(maxsize=1)
def _runtime() -> HumanityRuntime:
    return HumanityRuntime.create()


def reset_runtime_cache() -> None:
    if _runtime.cache_info().currsize:
        _runtime().close()
        _runtime.cache_clear()


def build_mcp(config: HumanityConfig | None = None) -> _MCPServer:
    """Create the MCPServer instance (respecting HUMANITY_ENABLE_MEMORY)."""
    cfg = config or HumanityConfig.from_env()
    server = _MCPServer("humanity-mcp", instructions=INSTRUCTIONS)

    def rt() -> HumanityRuntime:
        if config is not None:
            # Test / explicit-config mode creates an isolated runtime once per server.
            return bound_runtime  # type: ignore[name-defined]
        return _runtime()

    bound_runtime = HumanityRuntime.create(config=cfg) if config is not None else None

    # --- Social state & commitments ---

    @server.tool()
    def humanity_ingest_turn(
        text: str,
        speaker: str = "human",
        person_id: str | None = None,
        conversation_id: str = "",
    ) -> dict[str, Any]:
        """Record a user or assistant utterance and extract collaborative pragmatic signals."""
        r = rt()
        return r.social.ingest_turn(
            speaker=speaker,
            text=text,
            person_id=person_id or r.config.default_person_id,
            conversation_id=conversation_id,
        )

    @server.tool()
    def humanity_get_social_state(
        person_id: str | None = None,
        conversation_id: str = "",
        window_seconds: int | None = None,
    ) -> dict[str, Any]:
        """Inspect inferred dissatisfaction, continuation expectation, open loops, and disallowed moves."""
        r = rt()
        return r.social.get_social_state(
            person_id=person_id or r.config.default_person_id,
            conversation_id=conversation_id,
            window_seconds=window_seconds or r.config.default_window_seconds,
        ).model_dump(mode="json")

    @server.tool()
    def humanity_upsert_person(
        person_id: str,
        canonical_name: str,
        role: str = "collaborator",
        preferences: list[str] | None = None,
        boundaries: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """Persist working preferences, quality bars, and boundaries for a collaborator."""
        return (
            rt()
            .social.upsert_person(
                person_id=person_id,
                canonical_name=canonical_name,
                role=role,
                preferences=preferences,
                boundaries=boundaries,
                notes=notes,
            )
            .model_dump(mode="json")
        )

    @server.tool()
    def humanity_create_commitment(
        title: str,
        goal: str,
        criteria: list[str] | None = None,
        non_negotiables: list[str] | None = None,
        person_id: str | None = None,
        conversation_id: str = "",
        priority: int = 1,
    ) -> dict[str, Any]:
        """Register an active goal/commitment and its non-negotiable user acceptance criteria."""
        r = rt()
        return r.social.create_commitment(
            title=title,
            goal=goal,
            criteria=criteria,
            non_negotiables=non_negotiables,
            person_id=person_id or r.config.default_person_id,
            conversation_id=conversation_id,
            priority=priority,
        ).model_dump(mode="json")

    @server.tool()
    def humanity_complete_commitment(
        commitment_id: str,
        status: str = "completed",
        resolution_note: str = "",
    ) -> dict[str, Any]:
        """Mark a commitment completed (only after verification passes) or explicitly abandoned."""
        return (
            rt()
            .social.complete_commitment(
                commitment_id,
                status=status,
                resolution_note=resolution_note,
            )
            .model_dump(mode="json")
        )

    @server.tool()
    def humanity_list_open_loops(
        person_id: str | None = None,
        conversation_id: str = "",
    ) -> list[dict[str, Any]]:
        """List all open commitments and their non-negotiable quality criteria."""
        r = rt()
        items = r.social.list_commitments(
            person_id=person_id or r.config.default_person_id,
            status="open",
            conversation_id=conversation_id or None,
        )
        return [c.model_dump(mode="json") for c in items]

    # --- Theory of Mind & response audit ---

    @server.tool()
    def humanity_tom_check(
        situation: str,
        person_id: str | None = None,
        conversation_id: str = "",
        proposed_response: str = "",
        proposed_options: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run perspective-taking (ToM) and audit a draft reply/options before sending to the user.

        Flags premature abandonment options (e.g. 'should we stop here?' after dissatisfaction),
        premature victory claims while a review is unverified, and excessive sycophancy.
        """
        r = rt()
        open_rev = r.refutation.latest_open_review(conversation_id=conversation_id)
        has_unverified = False
        if open_rev is not None:
            decision = r.refutation.evaluate_readiness(open_rev.id)
            has_unverified = decision.decision != "PASS_TO_REPORT"
        return r.tom.check(
            situation=situation,
            person_id=person_id or r.config.default_person_id,
            conversation_id=conversation_id,
            proposed_response=proposed_response,
            proposed_options=proposed_options,
            has_unverified_review=has_unverified,
        ).model_dump(mode="json")

    # --- Anti-tunnel-vision & blind refutation gate ---

    @server.tool()
    def humanity_start_review(
        target_summary: str,
        claimed_fixes: list[str],
        required_axes: list[str] | None = None,
        conversation_id: str = "",
        commitment_id: str = "",
    ) -> dict[str, Any]:
        """Start a tracked quality review before claiming an artifact/fix succeeded."""
        return (
            rt()
            .refutation.start_review(
                target_summary=target_summary,
                claimed_fixes=claimed_fixes,
                required_axes=required_axes,
                conversation_id=conversation_id,
                commitment_id=commitment_id,
            )
            .model_dump(mode="json")
        )

    @server.tool()
    def humanity_prepare_blind_refutation(
        review_id: str,
        reference_artifacts: list[str] | None = None,
        candidate_artifacts: list[str] | None = None,
        non_negotiables: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generate a context-stripped adversarial packet (omits hypothesis/sunk effort) for blind review."""
        return rt().refutation.prepare_blind_refutation_packet(
            review_id=review_id,
            reference_artifacts=reference_artifacts,
            candidate_artifacts=candidate_artifacts,
            non_negotiables=non_negotiables,
        )

    @server.tool()
    def humanity_record_refutation(
        review_id: str,
        findings: list[dict[str, Any]],
        resolve_axes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Record refutation findings per orthogonal axis and return the updated readiness decision."""
        return (
            rt()
            .refutation.record_refutation(
                review_id=review_id,
                findings=findings,
                resolve_axes=resolve_axes,
            )
            .model_dump(mode="json")
        )

    @server.tool()
    def humanity_evaluate_readiness(
        review_id: str,
        close_on_pass: bool = False,
    ) -> dict[str, Any]:
        """Check whether an active review is allowed to report success (PASS_TO_REPORT vs HOLD/REFUTE)."""
        return (
            rt()
            .refutation.evaluate_readiness(
                review_id,
                close_on_pass=close_on_pass,
            )
            .model_dump(mode="json")
        )

    # --- Optional lightweight associative memory ---

    if cfg.enable_memory:

        @server.tool()
        def humanity_remember(
            content: str,
            kind: str = "rejection_criterion",
            person_id: str | None = None,
            tags: list[str] | None = None,
            salience: float = 0.75,
        ) -> dict[str, Any]:
            """Store a persistent preference, rejection criterion, or mistake pattern."""
            r = rt()
            assert r.memory is not None
            return r.memory.remember(
                content=content,
                kind=kind,
                person_id=person_id or r.config.default_person_id,
                tags=tags,
                salience=salience,
            )

        @server.tool()
        def humanity_recall(
            context: str,
            person_id: str | None = None,
            n_results: int = 5,
            kind_filter: str | None = None,
        ) -> list[dict[str, Any]]:
            """Recall relevant memories via Global Workspace relevance/novelty/salience competition."""
            r = rt()
            assert r.memory is not None
            return r.memory.recall(
                context=context,
                person_id=person_id or r.config.default_person_id,
                n_results=n_results,
                kind_filter=kind_filter,
                divergent=False,
            )

        @server.tool()
        def humanity_recall_divergent(
            context: str,
            person_id: str | None = None,
            n_results: int = 4,
        ) -> list[dict[str, Any]]:
            """Recall surprising/non-obvious constraints & past rejections to break tunnel vision."""
            r = rt()
            assert r.memory is not None
            return r.memory.recall(
                context=context,
                person_id=person_id or r.config.default_person_id,
                n_results=n_results,
                divergent=True,
            )

    return server


def main() -> None:
    mcp = build_mcp()
    mcp.run()


if __name__ == "__main__":
    main()
