"""Tests for optional lightweight associative memory & standalone schema initialization."""

from __future__ import annotations

from pathlib import Path

from humanity_core.runtime import HumanityRuntime
from humanity_core.storage import HumanityDB
from humanity_memory import MemoryStore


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


def test_memory_store_initializes_its_own_schema_on_core_db(tmp_path: Path) -> None:
    db = HumanityDB(tmp_path / "standalone.db")
    try:
        store = MemoryStore(db)
        rec = store.remember(content="Never regress core geometry", kind="rejection_criterion")
        hits = store.recall(context="geometry")
        assert len(hits) == 1
        assert hits[0]["id"] == rec["id"]
    finally:
        db.close()
