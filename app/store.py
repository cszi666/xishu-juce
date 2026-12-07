# -*- coding: utf-8 -*-
"""元数据与轨迹存储：SQLite，够用且零运维（毕设阶段不引入 PostgreSQL）。"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.config import get_settings

_LOCK = threading.RLock()
_conn: sqlite3.Connection | None = None

_SCHEMA = """
CREATE TABLE IF NOT EXISTS datasources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    filename TEXT NOT NULL,
    db_path TEXT NOT NULL,
    profile_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS traces (
    trace_id TEXT PRIMARY KEY,
    datasource_id TEXT NOT NULL,
    question TEXT NOT NULL,
    sql TEXT,
    status TEXT NOT NULL,
    latency_ms INTEGER,
    tokens_json TEXT,
    cost_usd REAL,
    steps_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY,
    datasource_id TEXT NOT NULL,
    status TEXT NOT NULL,
    report_json TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""


def _db() -> sqlite3.Connection:
    global _conn
    with _LOCK:
        if _conn is None:
            path = get_settings().data_dir / "sqlens.sqlite3"
            _conn = sqlite3.connect(str(path), check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(_SCHEMA)
            _conn.commit()
        return _conn


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ---------------------------------------------------------------- datasources
def add_datasource(name: str, filename: str, db_path: str, profile: dict) -> dict:
    ds_id = new_id("ds")
    with _LOCK:
        db = _db()
        db.execute(
            "INSERT INTO datasources (id,name,filename,db_path,profile_json,created_at) VALUES (?,?,?,?,?,?)",
            (ds_id, name, filename, db_path, json.dumps(profile, ensure_ascii=False), time.time()),
        )
        db.commit()
    return {"id": ds_id, "name": name, "filename": filename, "db_path": db_path,
            "profile": profile, "created_at": time.time()}


def list_datasources() -> list[dict]:
    rows = _db().execute("SELECT * FROM datasources ORDER BY created_at DESC").fetchall()
    return [_ds_row(r) for r in rows]


def get_datasource(ds_id: str) -> dict | None:
    row = _db().execute("SELECT * FROM datasources WHERE id=?", (ds_id,)).fetchone()
    return _ds_row(row) if row else None


def _ds_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "filename": row["filename"],
        "db_path": row["db_path"],
        "profile": json.loads(row["profile_json"]),
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------- traces
def save_trace(trace_id: str, datasource_id: str, question: str, sql: str | None,
               status: str, latency_ms: int, tokens: dict, cost_usd: float,
               steps: list[dict]) -> None:
    with _LOCK:
        db = _db()
        db.execute(
            "INSERT OR REPLACE INTO traces "
            "(trace_id,datasource_id,question,sql,status,latency_ms,tokens_json,cost_usd,steps_json,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (trace_id, datasource_id, question, sql, status, latency_ms,
             json.dumps(tokens, ensure_ascii=False), cost_usd,
             json.dumps(steps, ensure_ascii=False), time.time()),
        )
        db.commit()


def get_trace(trace_id: str) -> dict | None:
    row = _db().execute("SELECT * FROM traces WHERE trace_id=?", (trace_id,)).fetchone()
    if not row:
        return None
    return {
        "trace_id": row["trace_id"],
        "datasource_id": row["datasource_id"],
        "question": row["question"],
        "sql": row["sql"],
        "status": row["status"],
        "latency_ms": row["latency_ms"],
        "tokens": json.loads(row["tokens_json"] or "{}"),
        "cost_usd": row["cost_usd"],
        "steps": json.loads(row["steps_json"]),
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------- eval runs
def create_eval_run(datasource_id: str) -> str:
    run_id = new_id("ev")
    now = time.time()
    with _LOCK:
        db = _db()
        db.execute(
            "INSERT INTO eval_runs (run_id,datasource_id,status,report_json,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?)",
            (run_id, datasource_id, "running", None, now, now),
        )
        db.commit()
    return run_id


def finish_eval_run(run_id: str, report: dict) -> None:
    with _LOCK:
        db = _db()
        db.execute(
            "UPDATE eval_runs SET status=?, report_json=?, updated_at=? WHERE run_id=?",
            (report.get("status", "done"), json.dumps(report, ensure_ascii=False), time.time(), run_id),
        )
        db.commit()


def get_eval_run(run_id: str) -> dict | None:
    row = _db().execute("SELECT * FROM eval_runs WHERE run_id=?", (run_id,)).fetchone()
    if not row:
        return None
    report = json.loads(row["report_json"]) if row["report_json"] else {}
    report.setdefault("run_id", row["run_id"])
    report.setdefault("status", row["status"])
    return report


def latest_eval_run(datasource_id: str | None = None) -> dict | None:
    if datasource_id:
        row = _db().execute(
            "SELECT * FROM eval_runs WHERE datasource_id=? AND status='done' "
            "ORDER BY created_at DESC LIMIT 1", (datasource_id,)).fetchone()
    else:
        row = _db().execute(
            "SELECT * FROM eval_runs WHERE status='done' ORDER BY created_at DESC LIMIT 1").fetchone()
    if not row:
        return None
    return get_eval_run(row["run_id"])


def stats() -> dict[str, Any]:
    db = _db()
    return {
        "datasources": db.execute("SELECT COUNT(*) c FROM datasources").fetchone()["c"],
        "traces": db.execute("SELECT COUNT(*) c FROM traces").fetchone()["c"],
        "eval_runs": db.execute("SELECT COUNT(*) c FROM eval_runs").fetchone()["c"],
    }
