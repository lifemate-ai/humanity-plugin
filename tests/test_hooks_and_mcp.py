"""Tests for Antigravity & Claude Code lifecycle hooks and plugin manifest validity."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from humanity_plugin.hooks import (
    handle_agy_pre_invocation,
    handle_agy_stop,
    handle_claude_stop,
    handle_claude_user_prompt_submit,
)
from humanity_plugin.runtime import HumanityRuntime

REPO_ROOT = Path(__file__).resolve().parents[1]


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
        [sys.executable, "-m", "humanity_plugin.hooks", "agy", "pre-invocation"],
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


def test_all_plugin_manifests_are_valid() -> None:
    # Antigravity plugin.json allowed top-level keys only
    allowed = {
        "name",
        "description",
        "logo",
        "suggestedPrompts",
        "displayName",
        "version",
        "author",
        "homepage",
        "repository",
        "disabled",
    }
    agy_manifest = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert set(agy_manifest.keys()).issubset(allowed)
    assert agy_manifest["name"] == "humanity"
    assert len(agy_manifest["suggestedPrompts"]) == 3

    mcp_cfg = json.loads((REPO_ROOT / "mcp_config.json").read_text(encoding="utf-8"))
    assert "humanity" in mcp_cfg["mcpServers"]

    hooks_cfg = json.loads((REPO_ROOT / "hooks.json").read_text(encoding="utf-8"))
    assert "humanity-social-and-refutation" in hooks_cfg

    claude_manifest = json.loads(
        (REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    assert claude_manifest["name"] == "humanity"

    claude_mcp = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    assert "humanity" in claude_mcp["mcpServers"]

    claude_hooks = json.loads(
        (REPO_ROOT / "adapters" / "claude-code" / "hooks.json").read_text(encoding="utf-8")
    )
    assert "UserPromptSubmit" in claude_hooks["hooks"]

    codex_cfg = tomllib.loads(
        (REPO_ROOT / "adapters" / "codex" / "config.toml").read_text(encoding="utf-8")
    )
    assert "humanity" in codex_cfg["mcp_servers"]


def test_live_mcp_stdio_handshake_and_tom_call(tmp_path: Path) -> None:
    env = dict(os.environ, HUMANITY_DB_PATH=str(tmp_path / "mcp.db"))
    proc = subprocess.Popen(
        [sys.executable, "-m", "humanity_plugin.server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        assert proc.stdin is not None and proc.stdout is not None

        def send(msg: dict[str, object]) -> None:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "0.1"},
                },
            }
        )
        init_resp = json.loads(proc.stdout.readline())
        assert "result" in init_resp

        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        list_resp = json.loads(proc.stdout.readline())
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        assert len(tool_names) == 14
        assert "humanity_tom_check" in tool_names
        assert "humanity_prepare_blind_refutation" in tool_names

        send(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "humanity_tom_check",
                    "arguments": {
                        "situation": "あかん、顔が違う",
                        "proposed_options": ["今のまま打ち切る", "再学習する"],
                    },
                },
            }
        )
        call_resp = json.loads(proc.stdout.readline())
        payload = json.loads(call_resp["result"]["content"][0]["text"])
        assert payload["response_ok"] is False
        assert any(
            f["code"] == "premature_abandonment_option" for f in payload["anti_pattern_flags"]
        )
    finally:
        proc.terminate()
        proc.wait(timeout=5)
