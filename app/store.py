# -*- coding: utf-8 -*-
"""元数据与轨迹存储：默认 SQLite（零配置），可选 MySQL（写在 Navicat 里能直接看）。

切换方式（.env）：
    SQLENS_META_DSN=mysql://sqlens:密码@127.0.0.1:3306/sqlens

两张后端共用同一套 SQL，只差占位符与建表语句；
之所以不用 ORM，是因为这里的表就三张，手写 SQL 反而更好讲清楚。
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from app.config import get_settings

_LOCK = threading.RLock()
_conn: Any = None
_backend: str = "sqlite"

# ---------------------------------------------------------------- 建表语句
_DDL_SQLITE = """
CREATE TABLE IF NOT EXISTS datasource (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    filename TEXT NOT NULL,
    db_path TEXT NOT NULL,
    profile_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS trace (
    trace_id TEXT PRIMARY KEY,
    datasource_id TEXT NOT NULL,
    question TEXT NOT NULL,
    sql_text TEXT,
    status TEXT NOT NULL,
    latency_ms INTEGER,
    tokens_json TEXT,
    cost_usd REAL,
    steps_json TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS eval_run (
    run_id TEXT PRIMARY KEY,
    datasource_id TEXT NOT NULL,
    status TEXT NOT NULL,
    report_json TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_trace_ds ON trace (datasource_id, created_at);
"""

_DDL_MYSQL = """
CREATE TABLE IF NOT EXISTS datasource (
    id            VARCHAR(32)  NOT NULL PRIMARY KEY,
    name          VARCHAR(255) NOT NULL,
    filename      VARCHAR(255) NOT NULL,
    db_path       VARCHAR(512) NOT NULL,
    profile_json  LONGTEXT     NOT NULL,
    created_at    DOUBLE       NOT NULL,
    KEY idx_ds_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS trace (
    trace_id      VARCHAR(32)  NOT NULL PRIMARY KEY,
    datasource_id VARCHAR(32)  NOT NULL,
    question      VARCHAR(1000) NOT NULL,
    sql_text      LONGTEXT     NULL,
    status        VARCHAR(16)  NOT NULL,
    latency_ms    INT          NULL,
    tokens_json   TEXT         NULL,
    cost_usd      DOUBLE       NULL,
    steps_json    LONGTEXT     NOT NULL,
    created_at    DOUBLE       NOT NULL,
    KEY idx_trace_ds (datasource_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS eval_run (
    run_id        VARCHAR(32)  NOT NULL PRIMARY KEY,
    datasource_id VARCHAR(32)  NOT NULL,
    status        VARCHAR(16)  NOT NULL,
    report_json   LONGTEXT     NULL,
    created_at    DOUBLE       NOT NULL,
    updated_at    DOUBLE       NOT NULL,
    KEY idx_eval_ds (datasource_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# ---------------------------------------------------------------- 后端初始化
def _connect():
    global _conn, _backend
    s = get_settings()
    dsn = (s.meta_dsn or "").strip()
    if dsn.startswith("mysql"):
        import pymysql
        from urllib.parse import urlparse

        u = urlparse(dsn)
        try:
            _conn = pymysql.connect(
                host=u.hostname or "127.0.0.1",
                port=u.port or 3306,
                user=u.username or "root",
                password=u.password or "",
                database=(u.path or "/sqlens").lstrip("/"),
                charset="utf8mb4",
                autocommit=True,
                cursorclass=pymysql.cursors.DictCursor,
            )
        except Exception as exc:  # noqa: BLE001
            safe = f"mysql://{u.username or '?'}:***@{u.hostname or '?'}:{u.port or 3306}" \
                   f"{(u.path or '/sqlens')}"
            raise RuntimeError(
                f"无法连接 MySQL 元数据库（{safe}）：{exc}\n"
                f"请检查 .env 里的 SQLENS_META_DSN；也可以先删掉该配置退回 SQLite。"
                f"自检命令：python scripts/check_mysql.py"
            ) from exc
        _backend = "mysql"
        for stmt in _DDL_MYSQL.split(";"):
            if stmt.strip():
                with _conn.cursor() as cur:
                    cur.execute(stmt)
        return _conn

    path = s.data_dir / "sqlens.sqlite3"
    _conn = sqlite3.connect(str(path), check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.executescript(_DDL_SQLITE)
    _conn.commit()
    _backend = "sqlite"
    return _conn


def backend_name() -> str:
    _db()
    return _backend


def _db():
    global _conn
    with _LOCK:
        if _conn is None:
            _connect()
        elif _backend == "mysql":
            try:
                _conn.ping(reconnect=True)
            except Exception:  # noqa: BLE001 - 连接已断开就重建
                _conn = None
                _connect()
        return _conn


def _sql(sql: str) -> str:
    """统一用 ? 占位符写 SQL，MySQL 下转成 %s。"""
    if _backend == "mysql":
        return sql.replace("?", "%s")
    return sql


def _rows(sql: str, params: tuple | list = ()) -> list[dict]:
    # 必须整段持锁：一条连接被多个线程并发使用会让 MySQL 协议错位
    # （典型报错：Packet sequence number wrong - got 2 expected 1）
    with _LOCK:
        conn = _db()
        if _backend == "mysql":
            with conn.cursor() as cur:
                # 空参数时要省略 args，否则 pymysql 会把 SQL 里的 % 当占位符
                if params:
                    cur.execute(_sql(sql), params)
                else:
                    cur.execute(_sql(sql))
                return list(cur.fetchall())
        cur = conn.execute(_sql(sql), params)
        return [dict(r) for r in cur.fetchall()]


def _one(sql: str, params: tuple | list = ()) -> dict | None:
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _write(sql: str, params: tuple | list = ()) -> None:
    with _LOCK:
        conn = _db()
        if _backend == "mysql":
            with conn.cursor() as cur:
                if params:
                    cur.execute(_sql(sql), params)
                else:
                    cur.execute(_sql(sql))
            return
        conn.execute(_sql(sql), params)
        conn.commit()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ---------------------------------------------------------------- datasource
def add_datasource(name: str, filename: str, db_path: str, profile: dict) -> dict:
    ds_id = new_id("ds")
    now = time.time()
    _write(
        "INSERT INTO datasource (id,name,filename,db_path,profile_json,created_at) "
        "VALUES (?,?,?,?,?,?)",
        (ds_id, name, filename, db_path, json.dumps(profile, ensure_ascii=False), now),
    )
    return {"id": ds_id, "name": name, "filename": filename, "db_path": db_path,
            "profile": profile, "created_at": now}


def delete_datasource(ds_id: str) -> bool:
    """删除数据源记录（文件由调用方清理）。"""
    row = _one("SELECT id FROM datasource WHERE id=?", (ds_id,))
    if not row:
        return False
    _write("DELETE FROM trace WHERE datasource_id=?", (ds_id,))
    _write("DELETE FROM eval_run WHERE datasource_id=?", (ds_id,))
    _write("DELETE FROM datasource WHERE id=?", (ds_id,))
    return True


def list_datasources() -> list[dict]:
    return [_ds_row(r) for r in _rows("SELECT * FROM datasource ORDER BY created_at DESC")]


def get_datasource(ds_id: str) -> dict | None:
    row = _one("SELECT * FROM datasource WHERE id=?", (ds_id,))
    return _ds_row(row) if row else None


def _ds_row(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "filename": row["filename"],
        "db_path": row["db_path"],
        "profile": json.loads(row["profile_json"]),
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------- trace
def save_trace(trace_id: str, datasource_id: str, question: str, sql: str | None,
               status: str, latency_ms: int, tokens: dict, cost_usd: float,
               steps: list[dict]) -> None:
    payload = (trace_id, datasource_id, question, sql, status, latency_ms,
               json.dumps(tokens, ensure_ascii=False), cost_usd,
               json.dumps(steps, ensure_ascii=False), time.time())
    if _backend == "mysql":
        _write(
            "REPLACE INTO trace (trace_id,datasource_id,question,sql_text,status,latency_ms,"
            "tokens_json,cost_usd,steps_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            payload,
        )
    else:
        _write(
            "INSERT OR REPLACE INTO trace (trace_id,datasource_id,question,sql_text,status,"
            "latency_ms,tokens_json,cost_usd,steps_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            payload,
        )


def get_trace(trace_id: str) -> dict | None:
    row = _one("SELECT * FROM trace WHERE trace_id=?", (trace_id,))
    if not row:
        return None
    return {
        "trace_id": row["trace_id"],
        "datasource_id": row["datasource_id"],
        "question": row["question"],
        "sql": row["sql_text"],
        "status": row["status"],
        "latency_ms": row["latency_ms"],
        "tokens": json.loads(row["tokens_json"] or "{}"),
        "cost_usd": row["cost_usd"],
        "steps": json.loads(row["steps_json"]),
        "created_at": row["created_at"],
    }


def recent_traces(limit: int = 20) -> list[dict]:
    rows = _rows("SELECT trace_id,datasource_id,question,status,latency_ms,created_at "
                 "FROM trace ORDER BY created_at DESC LIMIT ?", (int(limit),))
    return rows


# ---------------------------------------------------------------- eval run
def create_eval_run(datasource_id: str) -> str:
    run_id = new_id("ev")
    now = time.time()
    _write(
        "INSERT INTO eval_run (run_id,datasource_id,status,report_json,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?)",
        (run_id, datasource_id, "running", None, now, now),
    )
    return run_id


def finish_eval_run(run_id: str, report: dict) -> None:
    _write(
        "UPDATE eval_run SET status=?, report_json=?, updated_at=? WHERE run_id=?",
        (report.get("status", "done"), json.dumps(report, ensure_ascii=False), time.time(), run_id),
    )


def get_eval_run(run_id: str) -> dict | None:
    row = _one("SELECT * FROM eval_run WHERE run_id=?", (run_id,))
    if not row:
        return None
    report = json.loads(row["report_json"]) if row["report_json"] else {}
    report.setdefault("run_id", row["run_id"])
    report.setdefault("status", row["status"])
    return report


def latest_eval_run(datasource_id: str | None = None) -> dict | None:
    if datasource_id:
        row = _one("SELECT * FROM eval_run WHERE datasource_id=? AND status='done' "
                   "ORDER BY created_at DESC LIMIT 1", (datasource_id,))
    else:
        row = _one("SELECT * FROM eval_run WHERE status='done' "
                   "ORDER BY created_at DESC LIMIT 1")
    if not row:
        return None
    return get_eval_run(row["run_id"])


def stats() -> dict[str, Any]:
    return {
        "datasources": _rows("SELECT COUNT(*) AS c FROM datasource")[0]["c"],
        "traces": _rows("SELECT COUNT(*) AS c FROM trace")[0]["c"],
        "eval_runs": _rows("SELECT COUNT(*) AS c FROM eval_run")[0]["c"],
    }

def recent_traces_full(limit: int = 200) -> list[dict]:
    """管理后台用：取最近 N 条轨迹的完整字段（含 tokens / steps）。"""
    rows = _rows(
        "SELECT trace_id,datasource_id,question,sql_text,status,latency_ms,tokens_json,"
        "cost_usd,steps_json,created_at FROM trace ORDER BY created_at DESC LIMIT ?",
        (int(limit),),
    )
    out = []
    for row in rows:
        try:
            tokens = json.loads(row.get("tokens_json") or "{}")
        except Exception:  # noqa: BLE001
            tokens = {}
        try:
            steps = json.loads(row.get("steps_json") or "[]")
        except Exception:  # noqa: BLE001
            steps = []
        out.append({
            "trace_id": row["trace_id"],
            "datasource_id": row["datasource_id"],
            "question": row["question"],
            "sql": row.get("sql_text"),
            "status": row.get("status"),
            "latency_ms": row.get("latency_ms"),
            "tokens": tokens,
            "cost_usd": row.get("cost_usd"),
            "steps": steps,
            "created_at": row.get("created_at"),
        })
    return out


def count_traces() -> int:
    return int(_rows("SELECT COUNT(*) AS c FROM trace")[0]["c"])


def count_eval_runs() -> int:
    return int(_rows("SELECT COUNT(*) AS c FROM eval_run")[0]["c"])

def rename_datasource(ds_id: str, name: str) -> bool:
    """只改显示名，不动数据文件。"""
    if not _one("SELECT id FROM datasource WHERE id=?", (ds_id,)):
        return False
    _write("UPDATE datasource SET name=? WHERE id=?", (name, ds_id))
    return True


def next_merge_name() -> str:
    """合并数据源的默认名：合并1、合并2……取现有最大序号 +1。"""
    rows = _rows("SELECT name FROM datasource WHERE name LIKE '合并%'")
    used = []
    for row in rows:
        tail = str(row.get("name") or "")[2:]
        if tail.isdigit():
            used.append(int(tail))
    return f"合并{(max(used) + 1) if used else 1}"

def next_join_name() -> str:
    """关联数据源的默认名：关联1、关联2……"""
    rows = _rows("SELECT name FROM datasource WHERE name LIKE '关联%'")
    used = [int(str(r.get("name") or "")[2:]) for r in rows if str(r.get("name") or "")[2:].isdigit()]
    return f"关联{(max(used) + 1) if used else 1}"