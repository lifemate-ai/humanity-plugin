"""Tests for optional lightweight associative memory & toggle behavior."""

from __future__ import annotations

import asyncio
from pathlib import Path

from humanity_plugin.config import HumanityConfig
from humanity_plugin.runtime import HumanityRuntime
from humanity_plugin.server import build_mcp


def test_memory_japanese_recall_and_divergent_competition(tmp_path: Path) -> None:
    rt = HumanityRuntime.create(db_path=tmp_path / "humanity.db", enable_memory=True)
    try:
        assert rt.memory is not None
        m1 = rt.memory.remember(
            content="キャロルの顔判定は花飾りや髪色ではなく、目の大きさ・縦位置・上まつ毛・短い顎で厳しく見る",
            kind="rejection_criterion",
            tags=["carol", "face", "lora"],
            salience=0.9,
        )
        m2 = rt.memory.remember(
            content="承認済みの50枚データセットは無断で枚数削減やキャプション改変をしてはいけない",
            kind="user_preference",
            tags=["dataset", "boundary"],
            salience=0.85,
        )
        rt.memory.link(source_id=m1["id"], target_id=m2["id"], link_type="related_to")

        hits = rt.memory.recall(context="キャロルの顔と目の位置が違う", n_results=2)
        assert len(hits) == 2
        assert hits[0]["id"] == m1["id"]
        assert hits[0]["relevance"] > 0.2

        # Divergent recall surfaces less-activated constraints too.
        div = rt.memory.recall(context="キャロルの顔", n_results=2, divergent=True)
        assert {item["id"] for item in div} == {m1["id"], m2["id"]}
    finally:
        rt.close()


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
