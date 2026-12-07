# -*- coding: utf-8 -*-
"""SQL 只读护栏。

不信任任何模型生成的 SQL：
1. 只允许单条 SELECT / WITH ... SELECT；
2. 只允许访问当前数据源里真实存在的表，禁止跨库/跨文件；
3. 禁止一切文件读取类表函数（read_csv、read_parquet、sqlite_scan……），
   否则模型可以用一条 SELECT 把整台机器的文件读出来；
4. 标量函数走白名单，白名单外的函数一律拒绝。
"""
from __future__ import annotations

import re
from typing import Iterable

import sqlglot
from sqlglot import exp

# 允许的标量 / 聚合函数（只列数据分析常用的，宁缺毋滥）
ALLOWED_FUNCTIONS = {
    "count", "sum", "avg", "mean", "min", "max", "median", "stddev", "stddev_pop",
    "stddev_samp", "var_pop", "var_samp", "round", "abs", "ceil", "ceiling", "floor",
    "coalesce", "nullif", "ifnull", "cast", "try_cast", "lower", "upper", "length",
    "substr", "substring", "trim", "ltrim", "rtrim", "concat", "concat_ws", "replace",
    "strftime", "strptime", "date_trunc", "date_part", "date_diff", "date_add",
    "extract", "year", "month", "day", "hour", "current_date", "current_timestamp",
    "now", "epoch", "greatest", "least", "power", "sqrt", "log", "ln", "exp",
    "percentile_cont", "percentile_disc", "quantile_cont", "quantile_disc",
    "row_number", "rank", "dense_rank", "lag", "lead", "first_value", "last_value",
    "string_agg", "list", "array_agg", "array_length", "unnest", "generate_series",
    "like", "ilike", "regexp_matches", "contains", "starts_with", "ends_with",
    "sum_no_overflow", "count_if", "bool_and", "bool_or", "any_value", "arg_max", "arg_min",
}

# 即使在白名单里出现也必须拒绝的破坏性节点类型。
# 用 getattr 逐个取，避免 sqlglot 版本差异导致整个模块 import 失败。
_FORBIDDEN_NAMES = (
    "Insert", "Update", "Delete", "Create", "Drop", "Alter", "Command",
    "Pragma", "Attach", "Detach", "Copy", "Export", "Import", "Set",
    "Use", "Grant", "LoadData", "Merge", "Transaction", "Commit", "Rollback",
    "TruncateTable", "Describe",
)
FORBIDDEN_NODES = tuple(getattr(exp, name) for name in _FORBIDDEN_NAMES if hasattr(exp, name))

# 这些函数即使被解析成普通函数也要拒绝（文件/系统访问）
DENY_FUNCTION_HINTS = (
    "read_csv", "read_parquet", "read_json", "parquet_scan", "csv_scan", "sqlite_scan",
    "postgres_scan", "mysql_scan", "delta_scan", "iceberg_scan", "glob", "httpfs",
    "sniff_csv", "parquet_metadata", "duckdb_", "pg_", "getenv", "read_text", "read_blob",
)


# sqlglot 会把部分函数改写成自己的规范名（date_trunc → timestamp_trunc 等），
# 因此除了显式白名单，还放行几个纯计算的函数前缀。
SAFE_PREFIXES = ("date_", "timestamp_", "time_", "str_", "regexp_", "array_", "json_", "safe_")


def _allowed_function(name: str) -> bool:
    return name in ALLOWED_FUNCTIONS or name.startswith(SAFE_PREFIXES)


class GuardResult(dict):
    @property
    def ok(self) -> bool:
        return bool(self.get("ok"))


def validate(sql: str, allowed_tables: Iterable[str]) -> dict:
    """返回 {ok, reason, sql}；ok=True 时 sql 为规范化后可直接执行的语句。"""
    if not sql or not sql.strip():
        return {"ok": False, "reason": "SQL 为空", "sql": ""}

    text = _strip_fences(sql)
    try:
        statements = sqlglot.parse(text, read="duckdb")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "reason": f"SQL 解析失败：{exc}", "sql": text}

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        return {"ok": False, "reason": "只允许一条 SQL 语句", "sql": text}
    ast = statements[0]

    if not isinstance(ast, exp.Query):
        kind = type(ast).__name__
        return {"ok": False, "reason": f"只允许查询语句，当前是 {kind}", "sql": text}
    for node in ast.walk():
        if isinstance(node, FORBIDDEN_NODES):
            return {"ok": False, "reason": f"包含被禁止的语句：{type(node).__name__}", "sql": text}

    allowed = {t.lower() for t in allowed_tables}
    # CTE 的名字不是真实表，放行
    cte_names = set()
    for cte in ast.find_all(exp.CTE):
        alias = cte.alias_or_name
        if alias:
            cte_names.add(alias.lower())

    for table in ast.find_all(exp.Table):
        name = (table.name or "").lower()
        if not name:
            return {"ok": False, "reason": "无法识别的表引用", "sql": text}
        if name in cte_names:
            continue
        if table.db or table.catalog:
            return {"ok": False, "reason": "禁止访问其他数据库或 schema", "sql": text}
        if name not in allowed:
            return {"ok": False, "reason": f"表 {name} 不在当前数据源中", "sql": text}

    for func in ast.find_all(exp.Func):
        fname = (func.sql_name() or "").lower() if hasattr(func, "sql_name") else ""
        if not fname:
            fname = type(func).__name__.lower()
        if any(h in fname for h in DENY_FUNCTION_HINTS):
            return {"ok": False, "reason": f"禁止使用文件/系统函数：{fname}", "sql": text}
        if isinstance(func, exp.Anonymous):
            anon = (func.name or "").lower()
            if any(h in anon for h in DENY_FUNCTION_HINTS) or not _allowed_function(anon):
                return {"ok": False, "reason": f"函数 {anon} 不在白名单中", "sql": text}
            continue
        if not _allowed_function(fname):
            return {"ok": False, "reason": f"函数 {fname} 不在白名单中", "sql": text}

    # 无 LIMIT 的明细查询自动收口，避免把整表拉进内存
    normalized = ast.sql(dialect="duckdb")
    if not ast.args.get("limit"):
        normalized = f"SELECT * FROM ({normalized}) AS _sqlens_guard LIMIT 500"

    return {"ok": True, "reason": None, "sql": normalized}


def _strip_fences(sql: str) -> str:
    s = sql.strip()
    if s.startswith("```"):
        s = "\n".join(ln for ln in s.splitlines() if not ln.strip().startswith("```")).strip()
    # 只从“行首的 SELECT / WITH”开始截取，避免把 WITH 前面的前缀也切掉、
    # 更不能把 CREATE TABLE ... AS SELECT 偷偷裁成一条 SELECT。
    lines = s.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"\s*(select|with)\b", line, re.I):
            s = "\n".join(lines[i:])
            break
    return s.strip().rstrip(";")
