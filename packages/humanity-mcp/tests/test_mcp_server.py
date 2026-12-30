"""Tests for humanity-mcp server tool registration and live stdio JSON-RPC."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from humanity_core.config import HumanityConfig
from humanity_mcp.server import build_mcp


def test_memory_can_be_disabled_cleanly(tmp_path: Path) -> None:
    cfg_off = HumanityConfig(db_path=tmp_path / "off.db", enable_memory=False)
    mcp_off = build_mcp(cfg_off)
    names_off = {t.name for t in asyncio.run(mcp_off.list_tools())}
    assert "humanity_tom_check" in names_off
    assert "humanity_prepare_blind_refutation" in names_off
    assert "humanity_remember" not in names_off
    assert "humanity_recall" not in names_off

    cfg_on = HumanityConfig(db_path=tmp_path / "on.db", enable_memory=True)
    mcp_on = build_mcp(cfg_on)
    names_on = {t.name for t in asyncio.run(mcp_on.list_tools())}
    assert "humanity_remember" in names_on
    assert "humanity_recall_divergent" in names_on


def test_live_mcp_stdio_handshake_and_tom_call(tmp_path: Path) -> None:
    env = dict(os.environ, HUMANITY_DB_PATH=str(tmp_path / "mcp.db"))
    proc = subprocess.Popen(
        [sys.executable, "-m", "humanity_mcp.server"],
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
