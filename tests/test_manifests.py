"""Repository-level plugin manifest and workspace configuration validation."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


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
    assert "--package" in mcp_cfg["mcpServers"]["humanity"]["args"]
    assert "humanity-mcp" in mcp_cfg["mcpServers"]["humanity"]["args"]

    hooks_cfg = json.loads((REPO_ROOT / "hooks.json").read_text(encoding="utf-8"))
    assert "humanity-social-and-refutation" in hooks_cfg
    pre_cmd = hooks_cfg["humanity-social-and-refutation"]["PreInvocation"][0]["command"]
    assert "--package humanity-hooks" in pre_cmd

    claude_manifest = json.loads(
        (REPO_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    assert claude_manifest["name"] == "humanity"

    claude_mcp = json.loads((REPO_ROOT / ".mcp.json").read_text(encoding="utf-8"))
    assert "humanity" in claude_mcp["mcpServers"]
    assert "--package" in claude_mcp["mcpServers"]["humanity"]["args"]

    claude_hooks = json.loads(
        (REPO_ROOT / "adapters" / "claude-code" / "hooks.json").read_text(encoding="utf-8")
    )
    assert "UserPromptSubmit" in claude_hooks["hooks"]
    claude_cmd = claude_hooks["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    assert "--package humanity-hooks" in claude_cmd

    codex_cfg = tomllib.loads(
        (REPO_ROOT / "adapters" / "codex" / "config.toml").read_text(encoding="utf-8")
    )
    assert "humanity" in codex_cfg["mcp_servers"]
    assert "--package" in codex_cfg["mcp_servers"]["humanity"]["args"]


def test_uv_virtual_workspace_layout() -> None:
    root_toml = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "project" not in root_toml
    assert root_toml["tool"]["uv"]["workspace"]["members"] == ["packages/*"]
    for member in ("humanity-core", "humanity-memory", "humanity-mcp", "humanity-hooks"):
        member_toml = tomllib.loads(
            (REPO_ROOT / "packages" / member / "pyproject.toml").read_text(encoding="utf-8")
        )
        assert member_toml["project"]["name"] == member
