"""Tests for Antigravity & Claude Code lifecycle hooks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from humanity_core.runtime import HumanityRuntime
from humanity_hooks.cli import (
    handle_agy_pre_invocation,
    handle_agy_stop,
    handle_claude_stop,
    handle_claude_user_prompt_submit,
)


def test_agy_pre_invocation_fires_on_dissatisfaction_and_debounces(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "h.db", enable_memory=True)
    try:
        rt.social.create_commitment(
            title="Carol LoRA",
            goal="True Carol face",
            non_negotiables=["Match ref 37 eye size & short chin"],
            conversation_id="c1",
        )
        # Neutral prompt -> quiet {}
        quiet = handle_agy_pre_invocation(
            {"conversationId": "c1", "invocationNum": 0, "lastUserInput": "こんにちは"},
            rt,
        )
        assert quiet == {}

        # Dissatisfied prompt at invocationNum=0 -> strict Antigravity PreInvocationHookResult
        injected = handle_agy_pre_invocation(
            {
                "conversationId": "c1",
                "invocationNum": 0,
                "lastUserInput": "あかん。顔がどうも違う感じになってる",
            },
            rt,
        )
        assert set(injected.keys()) == {"injectSteps", "terminationBehavior"}
        assert injected["terminationBehavior"] == ""
        msg = injected["injectSteps"][0]["systemMessage"]["systemMessage"]
        assert "Do NOT offer to stop/abandon" in msg
        assert "Match ref 37 eye size" in msg

        # invocationNum=1 mid-turn -> debounced {}
        debounced = handle_agy_pre_invocation(
            {
                "conversationId": "c1",
                "invocationNum": 1,
                "lastUserInput": "あかん。顔がどうも違う感じになってる",
            },
            rt,
        )
        assert debounced == {}
    finally:
        rt.close()


def test_agy_and_claude_stop_gates_block_unrefuted_review_once(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "h.db", enable_memory=False)
    try:
        # No open review -> allow stop
        assert (
            handle_agy_stop({"conversationId": "c1", "terminationReason": "NO_TOOL_CALL"}, rt) == {}
        )
        assert handle_claude_stop({"session_id": "c1", "stop_hook_active": False}, rt) == {}

        rt.refutation.start_review(
            target_summary="Carol LoRA v2",
            claimed_fixes=["Calibrated FFN dW/W"],
            conversation_id="c1",
        )

        # First stop -> continue / block with refutation reminder
        agy_out = handle_agy_stop(
            {
                "conversationId": "c1",
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
            rt,
        )
        assert agy_out["decision"] == "continue"
        assert "humanity_prepare_blind_refutation" in agy_out["reason"]

        # Guarded against infinite loop when continuationActive=True
        assert (
            handle_agy_stop(
                {
                    "conversationId": "c1",
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": True,
                },
                rt,
            )
            == {}
        )

        claude_out = handle_claude_stop({"session_id": "c1", "stop_hook_active": False}, rt)
        assert claude_out["decision"] == "block"
        assert handle_claude_stop({"session_id": "c1", "stop_hook_active": True}, rt) == {}

        # Claude UserPromptSubmit also injects cleanly on dissatisfaction
        c_prompt = handle_claude_user_prompt_submit(
            {"session_id": "c1", "prompt": "これは失敗、やり直して"},
            rt,
        )
        assert c_prompt["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
        assert "Do NOT offer to stop/abandon" in c_prompt["hookSpecificOutput"]["additionalContext"]
    finally:
        rt.close()


def test_hook_cli_subprocess_smoke(tmp_path: Path) -> None:
    env = dict(os.environ)
    env["HUMANITY_DB_PATH"] = str(tmp_path / "cli.db")
    proc = subprocess.run(
        [sys.executable, "-m", "humanity_hooks.cli", "agy", "pre-invocation"],
        input=json.dumps(
            {
                "conversationId": "sub1",
                "invocationNum": 0,
                "lastUserInput": "あかん、全然別人になっとる",
            }
        ),
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert "injectSteps" in out
    assert out["terminationBehavior"] == ""
