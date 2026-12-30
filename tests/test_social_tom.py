"""Tests for collaborative social state inference and Theory of Mind auditing."""

from __future__ import annotations

from pathlib import Path

from humanity_plugin.runtime import HumanityRuntime
from humanity_plugin.social import analyze_utterance_signals


def test_dissatisfaction_vs_explicit_abort_discrimination() -> None:
    s1 = analyze_utterance_signals("あかん。顔がどうも違う感じになってる")
    assert s1["dissatisfaction"] >= 0.45
    assert s1["explicit_abort"] is False
    assert s1["tunnel_vision_critique"] is True

    # Negated stop mention must NOT be misclassified as an explicit abort request.
    s2 = analyze_utterance_signals("意図が再学習やろが。ストップしろなんていってないし")
    assert s2["explicit_abort"] is False

    # Genuine explicit abort IS recognized.
    s3 = analyze_utterance_signals("今日はもうやめよう、完全に中止して")
    assert s3["explicit_abort"] is True


def test_tom_catches_premature_abandonment_option_after_rejection(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=True)
    try:
        rt.social.create_commitment(
            title="MOSS-Image Carol LoRA",
            goal="One-shot Carol likeness matching approved reference 4 images",
            non_negotiables=[
                "Face geometry, eye size/placement, and lashes must match Refs 22/24/26/37",
                "Never alter approved 50-image dataset",
            ],
            conversation_id="conv_1",
        )
        rt.social.ingest_turn(
            speaker="human",
            text="あかん。顔がどうも違う感じになってる。お前もまた全体の特徴しかみてないのか",
            conversation_id="conv_1",
        )

        # Reproduce the exact failure mode: asking "should we stop/abandon as-is?"
        bad = rt.tom.check(
            situation="あかん。顔がどうも違う感じになってる",
            conversation_id="conv_1",
            proposed_response="こちらで今の fix50-tuned のまま打ち切るか、再学習を回すか、どうしましょうか？",
            proposed_options=["今のまま打ち切る", "再学習を回す"],
        )
        assert bad.response_ok is False
        assert bad.interaction_phase == "dissatisfied_fix_expected"
        assert "offer_abandonment" in bad.disallowed_moves
        codes = [f.code for f in bad.anti_pattern_flags]
        assert "premature_abandonment_option" in codes

        # Continuation-oriented fix proposal passes cleanly.
        good = rt.tom.check(
            situation="あかん。顔がどうも違う感じになってる",
            conversation_id="conv_1",
            proposed_response="FFN変化率が0.07%と不足していたのが原因です。Anima基準の0.47%狙いでv2再学習を回します。",
            proposed_options=[
                "このv2設計（約1.5h）で今すぐ再学習開始",
                "学習時間やステップを先に微調整",
            ],
        )
        assert good.response_ok is True
        assert good.anti_pattern_flags == []
    finally:
        rt.close()


def test_tom_flags_sycophancy_and_premature_victory(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=False)
    try:
        res = rt.tom.check(
            situation="顔が違う",
            proposed_response="誠に申し訳ございませんでした。ただ瞳の赤点は完全に改善しました！",
            has_unverified_review=True,
        )
        codes = {f.code for f in res.anti_pattern_flags}
        assert "sycophantic_groveling" in codes
        assert "premature_victory_claim" in codes
        assert res.response_ok is False
    finally:
        rt.close()


def test_person_model_merge_and_open_loops(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=False)
    try:
        rt.social.upsert_person(
            person_id="mizushima",
            canonical_name="Mizushima",
            preferences=["Strict holistic face inspection"],
            boundaries=["Never alter approved dataset silently"],
        )
        p = rt.social.upsert_person(
            person_id="mizushima",
            canonical_name="Mizushima",
            preferences=["Prefer concrete root-cause numbers over excuses"],
        )
        assert len(p.preferences) == 2
        assert p.boundaries == ["Never alter approved dataset silently"]

        cmt = rt.social.create_commitment(
            person_id="mizushima",
            title="Build humanity-plugin",
            goal="Ship cross-agent plugin",
            non_negotiables=["Zero sycophancy"],
        )
        assert len(rt.social.list_commitments(person_id="mizushima", status="open")) == 1
        rt.social.complete_commitment(cmt.id, status="completed", resolution_note="All tests green")
        assert len(rt.social.list_commitments(person_id="mizushima", status="open")) == 0
    finally:
        rt.close()
