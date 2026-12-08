# -*- coding: utf-8 -*-
"""DuckDB 执行层：上传落库、结构剖析、受限查询。

设计要点：
- 每个数据源一个独立 .duckdb 文件，互不影响，删掉文件就等于删掉数据；
- 上传后立刻剖析（行数、类型、空值率、基数、样例值），剖析结果同时是
  提示词上下文与前端展示的唯一来源；
- 所有用户可见的查询都走 execute()，统一施加行数上限、内存上限与超时。
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from app.config import get_settings


class QueryTimeout(Exception):
    pass


class QueryError(Exception):
    pass


def safe_ident(name: str) -> str:
    """把文件名转成安全的表名：只留字母数字下划线，首字符不能是数字。"""
    s = re.sub(r"[^0-9A-Za-z_]+", "_", name).strip("_").lower()
    if not s:
        s = "t"
    if not (s[0].isalpha() or s[0] == "_"):
        s = f"t_{s}"
    return s[:60]


def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat(sep=" ") if isinstance(value, dt.datetime) else value.isoformat()
    if isinstance(value, dt.timedelta):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    return str(value)


def _quote_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def resolve_db_path(path: str | Path) -> Path:
    """把数据源里记录的路径解析成真实文件路径。

    数据库里优先存**相对路径**（如 `datasources/ab12.duckdb`），这样换机器、
    上云挂载数据卷都不会失效；老数据里是绝对路径，存在就直接用，
    不存在则按文件名回退到当前 data 目录，避免迁移后整个列表打不开。
    """
    p = Path(path)
    s = get_settings()
    if not p.is_absolute():
        return s.data_dir / p
    if p.exists():
        return p
    return s.ds_dir / p.name


def _connect(db_path: str | Path, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    s = get_settings()
    conn = duckdb.connect(str(db_path), read_only=read_only)
    try:
        conn.execute(f"SET memory_limit='{s.memory_limit}'")
        conn.execute(f"SET threads={max(1, int(s.threads))}")
    except Exception:  # 老版本或受限环境里设置失败不影响主流程
        pass
    return conn


def _normalize_csv_bytes(data: bytes) -> bytes:
    """把 GBK/GB18030 的 CSV 统一转成不带 BOM 的 UTF-8。

    DuckDB 的 read_csv_auto 不保证每个版本都支持 encoding 参数，
    所以编码转换放在进入 DuckDB 之前做，与版本无关。
    """
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding).lstrip("\ufeff").encode("utf-8")
        except UnicodeDecodeError:
            continue
    for encoding in ("gb18030", "gbk"):
        try:
            return data.decode(encoding).encode("utf-8")
        except UnicodeDecodeError:
            continue
    return data  # 实在认不出来就交给 DuckDB 自己判断


# ---------------------------------------------------------------- ingest
def ingest(filename: str, data: bytes) -> tuple[str, dict]:
    """把上传文件落成 DuckDB 表并返回 (db_path, profile)。"""
    s = get_settings()
    lower = filename.lower()
    if not (lower.endswith(".csv") or lower.endswith(".parquet")):
        raise QueryError("只支持 CSV 或 Parquet 文件")
    if not data:
        raise QueryError("文件为空")

    if lower.endswith(".csv"):
        data = _normalize_csv_bytes(data)

    token = uuid.uuid4().hex[:12]
    suffix = ".parquet" if lower.endswith(".parquet") else ".csv"
    raw_path = s.upload_dir / f"{token}{suffix}"
    raw_path.write_bytes(data)

    table = safe_ident(Path(filename).stem)
    db_path = s.ds_dir / f"{token}.duckdb"
    conn = _connect(db_path)
    try:
        if suffix == ".parquet":
            sql = f'CREATE OR REPLACE TABLE "{table}" AS SELECT * FROM read_parquet({_quote_literal(str(raw_path))})'
            conn.execute(sql)
        else:
            conn.execute(
                f'CREATE OR REPLACE TABLE "{table}" AS SELECT * FROM '
                f"read_csv_auto({_quote_literal(str(raw_path))}, header=true, sample_size=20000)"
            )
        profile = profile_db(db_path, conn)
    finally:
        conn.close()
    relative = db_path.relative_to(s.data_dir).as_posix() if db_path.is_relative_to(s.data_dir) else str(db_path)
    return relative, {"tables": profile, "table_name": table, "file": filename}


def profile_db(db_path: str | Path, conn: duckdb.DuckDBPyConnection | None = None) -> list[dict]:
    own = conn is None
    if own:
        conn = _connect(resolve_db_path(db_path), read_only=True)
    s = get_settings()
    try:
        names = [r[0] for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()]
        tables = []
        for name in names:
            # 用 information_schema 而不是 DESCRIBE：DESCRIBE 的输出列名随版本变化
            cols = conn.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema='main' AND table_name=? ORDER BY ordinal_position",
                [name],
            ).fetchall()
            rows = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            columns = []
            for col_name, col_type in cols[: s.max_columns_profiled]:
                try:
                    nulls, distinct = conn.execute(
                        f'SELECT COUNT(*)-COUNT("{col_name}"), COUNT(DISTINCT "{col_name}") FROM "{name}"'
                    ).fetchone()
                except Exception:
                    nulls, distinct = None, None
                samples: list[str] = []
                if distinct is not None and 0 < distinct <= 50:
                    try:
                        samples = [str(r[0]) for r in conn.execute(
                            f'SELECT DISTINCT "{col_name}" FROM "{name}" '
                            f'WHERE "{col_name}" IS NOT NULL LIMIT 5').fetchall()]
                    except Exception:
                        samples = []
                columns.append({
                    "name": col_name,
                    "type": col_type,
                    "null_ratio": round(float(nulls) / rows, 3) if rows and nulls is not None else 0.0,
                    "distinct": int(distinct) if distinct is not None else None,
                    "samples": samples,
                })
            tables.append({"name": name, "rows": rows, "columns": columns})
        return tables
    finally:
        if own:
            conn.close()


# ---------------------------------------------------------------- execute
def execute(db_path: str | Path, sql: str, max_rows: int | None = None) -> dict:
    """执行一条已通过护栏的 SQL，返回列名、行、耗时。"""
    db_path = resolve_db_path(db_path)
    s = get_settings()
    limit = (max_rows or s.max_rows) + 1  # 多取一行用来判断是否被截断
    wrapped = f'SELECT * FROM ({sql}) AS _sqlens_sub LIMIT {limit}'
    started = time.perf_counter()

    conn = _connect(db_path, read_only=True)
    box: dict[str, Any] = {}

    def work() -> None:
        try:
            box["rows"] = conn.execute(wrapped).fetchall()
            box["columns"] = [d[0] for d in conn.description] if conn.description else []
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(s.query_timeout_s)
    if worker.is_alive():
        try:
            conn.interrupt()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        raise QueryTimeout(f"查询超过 {s.query_timeout_s:.0f} 秒被中断，请加过滤条件或缩小范围")

    try:
        conn.close()
    except Exception:
        pass

    if "error" in box:
        raise QueryError(str(box["error"]))

    raw_rows = box.get("rows", [])
    truncated = len(raw_rows) > s.max_rows
    rows = [[to_jsonable(v) for v in row] for row in raw_rows[: s.max_rows]]
    return {
        "columns": box.get("columns", []),
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def sample_rows(db_path: str | Path, table: str, limit: int = 3) -> list[list[Any]]:
    try:
        conn = _connect(resolve_db_path(db_path), read_only=True)
        rows = conn.execute(f'SELECT * FROM "{table}" LIMIT {limit}').fetchall()
        conn.close()
        return [[to_jsonable(v) for v in r] for r in rows]
    except Exception:
        return []

def combine_datasources(entries: list[dict]) -> tuple[str, dict]:
    """把多个数据源的表合并到一个新 DuckDB 里。

    用于"选两份数据一起分析"：各自 ATTACH 只读，再把表复制进新库；
    表名冲突时给后加入的加序号后缀，保证都能被问到。
    """
    s = get_settings()
    token = uuid.uuid4().hex[:12]
    out = s.data_dir / "datasources" / f"combo_{token}.duckdb"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    conn = duckdb.connect(str(out))
    used: set[str] = set()
    try:
        for i, ds in enumerate(entries):
            src = resolve_db_path(ds["db_path"]).as_posix()
            alias = f"src{i}"
            conn.execute(f"ATTACH '{src}' AS {alias} (READ_ONLY)")
            tables = [r[0] for r in conn.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_catalog=? AND table_schema='main'", [alias]).fetchall()]
            for t in tables:
                name = t if t not in used else f"{t}_{i}"
                used.add(name)
                conn.execute(f'CREATE TABLE main."{name}" AS SELECT * FROM {alias}."{t}"')
            conn.execute(f"DETACH {alias}")
        profile = {"tables": profile_db(out, conn=conn)}
    finally:
        conn.close()
    return str(Path("datasources") / out.name), profile

def join_datasources(left: dict, right: dict, left_key: str, right_key: str,
                     how: str = "inner") -> tuple[str, dict]:
    """把两个数据源按指定键关联成一张宽表，生成新的数据源。

    与 combine_datasources 的区别：combine 只是把表放在库里各问各的，
    join 会真的按关联键合并成一张表，可以直接做跨表计算。
    """
    s = get_settings()
    token = uuid.uuid4().hex[:12]
    out = s.data_dir / "datasources" / f"join_{token}.duckdb"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()

    how = how if how in {"inner", "left", "right", "full"} else "inner"
    left_table = left["profile"]["tables"][0]["name"]
    right_table = right["profile"]["tables"][0]["name"]
    for ds, key in ((left, left_key), (right, right_key)):
        cols = {c["name"] for c in ds["profile"]["tables"][0]["columns"]}
        if key not in cols:
            raise QueryError(f"关联键「{key}」不在表 {ds['profile']['tables'][0]['name']} 中")

    conn = duckdb.connect(str(out))
    try:
        conn.execute(f"ATTACH '{resolve_db_path(left['db_path']).as_posix()}' AS l (READ_ONLY)")
        conn.execute(f"ATTACH '{resolve_db_path(right['db_path']).as_posix()}' AS r (READ_ONLY)")
        # 右表除关联键外的列都带 r_ 前缀，避免同名列互相覆盖
        right_cols = [c["name"] for c in right["profile"]["tables"][0]["columns"]]
        right_select = ", ".join(
            f'r."{name}" AS "r_{name}"' for name in right_cols if name != right_key
        )
        name = f"{left_table}_x_{right_table}"[:60]
        conn.execute(
            f'CREATE TABLE "{name}" AS SELECT l.*, {right_select} '
            f'FROM l."{left_table}" AS l {how.upper()} JOIN r."{right_table}" AS r '
            f'ON l."{left_key}" = r."{right_key}"'
        )
        # 必须先断开 ATTACH：否则 profile_db 会在信息模式里看到外部库的表而报错
        conn.execute("DETACH l")
        conn.execute("DETACH r")
        profile = {"tables": profile_db(out, conn=conn)}
    finally:
        conn.close()
    return str(Path("datasources") / out.name), profile