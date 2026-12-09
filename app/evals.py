# -*- coding: utf-8 -*-
"""评测：执行等价（EX）+ 分组统计 + 失败归因。

判定口径：把“模型生成的 SQL”和“标准 SQL”各自执行一遍，比较结果集
（忽略行序、统一类型与精度）。这比字符串比对可靠，也比人工看快得多。
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from app import store
from app.config import get_settings
from app.duck import QueryError, execute
from app.guard import validate
from app.evalgen import load_generated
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


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _cells_equal(a: Any, b: Any) -> bool:
    """数值按 2 位小数 + 相对容差比较；"占比"允许小数与百分数互换。"""
    if _is_num(a) and _is_num(b):
        ka, kb = round(float(a), 2), round(float(b), 2)
        if abs(ka - kb) <= max(0.011, 0.005 * abs(kb)):
            return True
        # 0.2016 vs 20.16：一边是比例、一边是百分数（用原始值比，避免先四舍五入失真）
        fa, fb = float(a), float(b)
        if abs(fa * 100 - fb) <= max(0.011, 0.005 * abs(fb)) and abs(fb) <= 100:
            return True
        if abs(fa - fb * 100) <= max(0.011, 0.005 * abs(fa)) and abs(fa) <= 100:
            return True
        return False
    if a is None or b is None:
        return a is b
    sa, sb = str(a).strip(), str(b).strip()
    if sa == sb:
        return True
    # 日期只差"精度"（2025-06 vs 2025-06-01）或分隔符，视为一致
    pa, pb = _date_parts(sa), _date_parts(sb)
    if pa and pb:
        if pa[:2] != pb[:2]:
            return False
        if pa[2] is None or pb[2] is None:
            return True          # 一边只到月，视为一致
        return pa[2] == pb[2]
    return False


_DATE_RE = re.compile(r"^(\d{4})[-/](\d{1,2})(?:[-/](\d{1,2}))?(?:[ T](\d{1,2}):(\d{2}))?")


def _date_parts(text: str) -> tuple | None:
    """把日期字符串拆成可比较的层级：年、月、日（缺的层级当作通配）。"""
    m = _DATE_RE.match(text)
    if not m:
        return None
    year, month, day = m.group(1), m.group(2), m.group(3)
    return (year, int(month), int(day) if day else None)


def _sort_key(row: list) -> tuple:
    return tuple((0, float(v)) if _is_num(v) else (1, str(v)) for v in row)


def _norm_rows(rows: list[list]) -> list[list]:
    return sorted(rows, key=_sort_key)


def _project(data: dict, columns: list[str]) -> dict | None:
    """按列名取子集：模型多返回几列不算错，只要标准答案要的列都在。"""
    idx = []
    for name in columns:
        if name not in data["columns"]:
            return None
        idx.append(data["columns"].index(name))
    return {"columns": list(columns), "rows": [[row[i] for i in idx] for row in data["rows"]]}


def same_result(a: dict, b: dict) -> bool:
    """执行等价：标准答案的列在结果里取值一致即算通过。

    允许两种合理差异：① 模型多给了列（按列名取子集比较）；
    ② 数值精度/比例与百分数/日期精度（见 _cells_equal）。
    """
    # b 是标准答案；把模型结果投影到标准答案的列上再比
    if len(a["columns"]) == len(b["columns"]):
        proj_a = a
    else:
        proj_a = _project(a, b["columns"])
        if proj_a is None:
            return False
    rows_a, rows_b = _norm_rows(proj_a["rows"]), _norm_rows(b["rows"])
    if len(rows_a) != len(rows_b):
        return False
    return all(_cells_equal(x, y) for row_a, row_b in zip(rows_a, rows_b) for x, y in zip(row_a, row_b))


def run_eval(run_id: str, ds: dict) -> None:
    ds_tables = [t["name"] for t in ds["profile"]["tables"]]
    # 同一份评测集里可能有多张表的用例，只跑与当前数据源相关的
    # 内置评测集（按表名匹配）+ 为该数据源自动生成/上传的用例
    file_cases = [c for c in load_cases() if any(t in (c.get("gold_sql") or "") for t in ds_tables)]
    gen_cases = [c for c in load_generated(ds["id"]) if any(t in (c.get("gold_sql") or "") for t in ds_tables)]
    cases = file_cases + gen_cases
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
