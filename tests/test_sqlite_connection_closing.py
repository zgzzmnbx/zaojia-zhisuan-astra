"""Regression tests ensuring Astra and adapted engine SQLite connections always close."""
from __future__ import annotations

import gc
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "03-Src"))
import server
import collaboration_lifecycle
import gork_notifications
import weknora
from workspace import ClosingConnection
from app import (
    business_tasks,
    external_task_dispatch,
    feishu_app_bot,
    knowledge_memory,
    llm_usage,
    project_ledger,
    project_spatial,
    trusted_experience,
)


def _live_connections_for(db_path: Path) -> int:
    # Do not call gc.collect(): the leak only manifests when refcounting fails
    # to release closed connections immediately under Python 3.14 incremental GC.
    target = str(db_path)
    count = 0
    for obj in gc.get_objects():
        if isinstance(obj, sqlite3.Connection):
            try:
                rows = obj.execute("PRAGMA database_list").fetchall()
            except sqlite3.ProgrammingError:
                # Closed connections cannot execute statements and hold no OS handle.
                continue
            if any(str(row[2]) == target for row in rows):
                count += 1
    return count


def test_closing_connection_commits_rolls_back_and_closes(tmp_path):
    db_path = tmp_path / "tx.sqlite3"
    store = feishu_app_bot.TaskStore(db_path)

    with store._connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
        conn.execute("INSERT INTO kv VALUES ('a', '1')")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")

    with pytest.raises(RuntimeError):
        with store._connect() as failed_conn:
            failed_conn.execute("INSERT INTO kv VALUES ('b', '2')")
            raise RuntimeError("abort")
    with pytest.raises(sqlite3.ProgrammingError):
        failed_conn.execute("SELECT 1")

    with store._connect() as verify_conn:
        rows = verify_conn.execute("SELECT k, v FROM kv ORDER BY k").fetchall()
    assert [(r["k"], r["v"]) for r in rows] == [("a", "1")]
    assert _live_connections_for(db_path) == 0


def test_task_store_polling_does_not_leak_connections_or_handles(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.sqlite3"
    store = feishu_app_bot.TaskStore(db_path)
    monkeypatch.setattr(feishu_app_bot, "credential_profiles", lambda: [{"profile_id": "default"}])
    monkeypatch.setattr(feishu_app_bot, "is_bot_enabled", lambda _pid=None: True)

    for _ in range(200):
        assert store.claim_next("default") is None

    assert _live_connections_for(db_path) == 0


def test_all_adapted_engine_stores_close_connections_on_exit(tmp_path):
    stores = [
        (feishu_app_bot.TaskStore(tmp_path / "tasks.sqlite3"), tmp_path / "tasks.sqlite3"),
        (external_task_dispatch.ExternalDispatchStore(tmp_path / "dispatch.sqlite3"), tmp_path / "dispatch.sqlite3"),
        (business_tasks.BusinessTaskStore(tmp_path / "business.sqlite3"), tmp_path / "business.sqlite3"),
        (knowledge_memory.KnowledgeMemoryStore(tmp_path / "km.sqlite3"), tmp_path / "km.sqlite3"),
        (llm_usage.LlmUsageLedger(tmp_path / "llm.sqlite3", tmp_path), tmp_path / "llm.sqlite3"),
        (project_ledger.ProjectLedger(tmp_path / "ledger.sqlite3", tmp_path), tmp_path / "ledger.sqlite3"),
        (project_spatial.ProjectSpatialStore(tmp_path / "ledger.sqlite3"), tmp_path / "ledger.sqlite3"),
        (trusted_experience.TrustedExperienceStore(tmp_path / "trusted.sqlite3"), tmp_path / "trusted.sqlite3"),
    ]
    for store, db_path in stores:
        for _ in range(10):
            with store._connect() as conn:
                conn.execute("SELECT 1").fetchone()
        assert _live_connections_for(db_path) == 0, f"leaked connection in {type(store).__name__}"


def test_astra_adapter_sqlite_helpers_close_and_persist(tmp_path, monkeypatch):
    # 1. collaboration_lifecycle.unfinished_queue
    qdb = tmp_path / "queue.sqlite3"
    with ClosingConnection(qdb) as conn:
        conn.execute("CREATE TABLE bot_inbox (profile TEXT, state TEXT)")
        conn.execute("INSERT INTO bot_inbox VALUES ('default', 'pending')")
    for _ in range(20):
        assert collaboration_lifecycle.unfinished_queue(qdb, ["default"]) == {"bot_inbox": 1}
    assert _live_connections_for(qdb) == 0

    # 2. gork_notifications.review_delivery_event
    gdb = tmp_path / "gork_dispatch.sqlite3"
    with ClosingConnection(gdb) as conn:
        conn.execute(
            "CREATE TABLE tasks (task_id TEXT, source_task_id TEXT, task_kind TEXT, "
            "submission_delivery_status TEXT, review_card_status TEXT, submission_hash TEXT, "
            "review_round INTEGER, platform_profile_id TEXT, submission_received_at TEXT)"
        )
        conn.execute("CREATE TABLE dispatch_attempts (task_id TEXT, status TEXT, step TEXT, created_at TEXT)")
    for _ in range(20):
        assert gork_notifications.review_delivery_event({"event_id": "T1:sent"}, "a" * 32, gdb) is None
    assert _live_connections_for(gdb) == 0

    # 3. weknora citation persistence + read
    cdb = tmp_path / "citations.sqlite3"
    monkeypatch.setattr(weknora, "CITATION_DB", cdb)
    weknora._save_citation({"citation_id": "cit-1", "title": "规则文档", "excerpt": "条款原文"})
    for _ in range(20):
        loaded = weknora._load_citation("cit-1")
        assert loaded is not None and loaded["title"] == "规则文档"
    assert _live_connections_for(cdb) == 0
