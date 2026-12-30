"""Tests for the anti-tunnel-vision blind refutation gate."""

from __future__ import annotations

from pathlib import Path

from humanity_plugin.runtime import HumanityRuntime


def test_self_audit_cannot_bypass_blind_refutation(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=False)
    try:
        rev = rt.refutation.start_review(
            target_summary="MOSS-Image Carol LoRA v1",
            claimed_fixes=["Removed red dot in pupils", "Pink hair flowers appeared"],
            required_axes=["facial_geometry_identity"],
            conversation_id="conv_1",
        )

        # Even if agent self-reports all axes clear, source='self_audit' is rejected!
        decision = rt.refutation.record_refutation(
            review_id=rev.id,
            findings=[
                {
                    "axis": a,
                    "severity": "clear",
                    "finding": "Looks great to me",
                    "source": "self_audit",
                }
                for a in rev.required_axes
            ],
        )
        assert decision.decision == "REQUIRE_REFUTATION"
        assert "blind_refutation" in decision.reason or "metric_tool" in decision.reason
    finally:
        rt.close()


def test_blind_packet_strips_hypothesis_and_blocks_on_contradiction(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=False)
    try:
        rev = rt.refutation.start_review(
            target_summary="MOSS-Image Carol LoRA v1",
            claimed_fixes=["SECRET_HYPOTHESIS_RED_DOT_FIXED"],
            required_axes=["facial_geometry_identity"],
            conversation_id="conv_2",
        )
        packet = rt.refutation.prepare_blind_refutation_packet(
            review_id=rev.id,
            reference_artifacts=["ref_37.png", "ref_26.png"],
            candidate_artifacts=["cand_park.png"],
            non_negotiables=["Same character face geometry without accessories"],
        )
        # Context-stripped prompt must NOT leak the parent's claimed fix hypothesis.
        assert "SECRET_HYPOTHESIS_RED_DOT_FIXED" not in packet["blind_critic_prompt"]
        assert "facial_geometry_identity" in packet["axes_to_attack"]

        # Blind critic spots the holistic face mismatch -> HOLD_AND_FIX!
        d1 = rt.refutation.record_refutation(
            review_id=rev.id,
            findings=[
                {
                    "axis": "facial_geometry_identity",
                    "severity": "high",
                    "finding": "Eyes too small and high; chin too long; looks like a different character.",
                    "evidence": "Side-by-side vs ref_37.png",
                    "source": "blind_refutation",
                },
                {
                    "axis": "holistic_identity_or_intent",
                    "severity": "high",
                    "finding": "Overall anime style reverted to base model default.",
                    "source": "blind_refutation",
                },
                {
                    "axis": "regressions_outside_fix_target",
                    "severity": "clear",
                    "finding": "No color artifacts observed.",
                    "source": "blind_refutation",
                },
                {
                    "axis": "non_negotiable_user_criteria",
                    "severity": "high",
                    "finding": "Fails reference identity criterion.",
                    "source": "blind_refutation",
                },
            ],
        )
        assert d1.decision == "HOLD_AND_FIX"
        assert len(d1.open_high_contradictions) == 3

        # If a second pass still fails to reduce high contradictions -> ESCALATE_WITH_PLAN.
        d2 = rt.refutation.record_refutation(
            review_id=rev.id,
            findings=[
                {
                    "axis": "facial_geometry_identity",
                    "severity": "high",
                    "finding": "Still looks like a different face.",
                    "source": "blind_refutation",
                }
            ],
        )
        assert d2.decision == "ESCALATE_WITH_PLAN"
        assert d2.overthinking_detected is True

        # After fixing and resolving axes with clean blind verification -> PASS_TO_REPORT.
        d3 = rt.refutation.record_refutation(
            review_id=rev.id,
            resolve_axes=[
                "facial_geometry_identity",
                "holistic_identity_or_intent",
                "non_negotiable_user_criteria",
            ],
            findings=[
                {
                    "axis": "facial_geometry_identity",
                    "severity": "clear",
                    "finding": "Eye size, placement, lashes, and short rounded chin match ref_37/26.",
                    "source": "blind_refutation",
                }
            ],
        )
        assert d3.decision == "PASS_TO_REPORT"
        closed = rt.refutation.evaluate_readiness(rev.id, close_on_pass=True)
        assert closed.decision == "PASS_TO_REPORT"
        assert rt.refutation.latest_open_review(conversation_id="conv_2") is None
    finally:
        rt.close()
