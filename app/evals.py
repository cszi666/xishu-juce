# -*- coding: utf-8 -*-
"""评测：执行等价（EX）+ 分组统计 + 失败归因。

判定口径：把“模型生成的 SQL”和“标准 SQL”各自执行一遍，比较结果集
（忽略行序、统一类型与精度）。这比字符串比对可靠，也比人工看快得多。
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from app import store
from app.config import get_settings
from app.duck import QueryError, execute
from app.guard import validate
from app.nl2sql import PipelineError, run_pipeline

_running: dict[str, threading.Thread] = {}
_lock = threading.Lock()


def load_cases(path: Path | None = None) -> list[dict]:
    s = get_settings()
    path = path or s.eval_file
    if not Path(path).exists():
        return []
    cases = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            cases.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return cases


def _norm_cell(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, bool):
        return value
    return value


def _norm_rows(rows: list[list]) -> list[tuple]:
    return sorted(tuple(_norm_cell(v) for v in row) for row in rows)


def same_result(a: dict, b: dict) -> bool:
    if len(a["columns"]) != len(b["columns"]):
        return False
    return _norm_rows(a["rows"]) == _norm_rows(b["rows"])


def run_eval(run_id: str, ds: dict) -> None:
    ds_tables = [t["name"] for t in ds["profile"]["tables"]]
    # 同一份评测集里可能有多张表的用例，只跑与当前数据源相关的
    cases = [c for c in load_cases() if any(t in (c.get("gold_sql") or "") for t in ds_tables)]
    total = len(cases)
    passed = 0
    failures = []
    groups: dict[str, dict[str, int]] = {}
    latencies: list[int] = []
    costs: list[float] = []

    for case in cases:
        question = case.get("question", "")
        gold_sql = case.get("gold_sql", "")
        group = case.get("group", "未分组")
        groups.setdefault(group, {"total": 0, "passed": 0})
        groups[group]["total"] += 1

        try:
            gold_check = validate(gold_sql, [t["name"] for t in ds["profile"]["tables"]])
            if not gold_check["ok"]:
                raise QueryError(f"标准 SQL 本身不合法：{gold_check['reason']}")
            gold = execute(ds["db_path"], gold_check["sql"])
            answer = run_pipeline(ds, question)
            latencies.append(answer["latency_ms"])
            costs.append(answer["cost_usd"])
            if same_result(answer, gold):
                passed += 1
                groups[group]["passed"] += 1
            else:
                failures.append({
                    "question": question,
                    "error": "结果与标准答案不一致",
                    "sql": answer["sql"],
                    "gold_sql": gold_sql,
                    "got_rows": answer["row_count"],
                    "want_rows": gold["row_count"],
                })
        except (PipelineError, QueryError, Exception) as exc:  # noqa: BLE001
            failures.append({"question": question, "error": str(exc)[:300], "sql": None, "gold_sql": gold_sql})

    report = {
        "run_id": run_id,
        "status": "done",
        "datasource_id": ds["id"],
        "total": total,
        "passed": passed,
        "ex_rate": round(passed / total, 4) if total else 0.0,
        "avg_latency_ms": int(sum(latencies) / len(latencies)) if latencies else 0,
        "avg_cost_usd": round(sum(costs) / len(costs), 6) if costs else 0.0,
        "failures": failures,
        "groups": groups,
        "finished_at": time.time(),
    }
    store.finish_eval_run(run_id, report)


def start_eval(ds: dict) -> str:
    run_id = store.create_eval_run(ds["id"])
    thread = threading.Thread(target=_guarded_run, args=(run_id, ds), daemon=True)
    with _lock:
        _running[run_id] = thread
    thread.start()
    return run_id


def _guarded_run(run_id: str, ds: dict) -> None:
    try:
        run_eval(run_id, ds)
    except Exception as exc:  # noqa: BLE001
        store.finish_eval_run(run_id, {
            "run_id": run_id, "status": "failed", "error": str(exc)[:400],
            "total": 0, "passed": 0, "ex_rate": 0.0, "failures": [], "groups": {},
            "avg_latency_ms": 0, "avg_cost_usd": 0.0,
        })
