# -*- coding: utf-8 -*-
"""管理后台接口：把"刚才测试了什么"一次查清楚。

数据量很小（毕设场景），所以聚合放在 Python 里做，SQL 只负责取行——
这样 SQLite 与 MySQL 两套后端都能用同一段逻辑。
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter

from app import store

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/overview")
def overview(limit: int = 50, days: int = 7) -> dict:
    """概览 + 最近记录 + 按天统计。"""
    limit = max(1, min(int(limit), 200))
    days = max(1, min(int(days), 30))

    sources = store.list_datasources()
    traces = store.recent_traces_full(limit=500)

    total_tokens = 0
    total_cost = 0.0
    ok = failed = suspect = unsupported = 0
    per_day: dict[str, dict] = defaultdict(lambda: {"questions": 0, "latency_sum": 0, "latency_n": 0})

    cutoff = (datetime.now() - timedelta(days=days - 1)).date().isoformat()
    for tr in traces:
        tokens = tr.get("tokens") or {}
        total_tokens += int(tokens.get("prompt", 0)) + int(tokens.get("completion", 0))
        total_cost += float(tr.get("cost_usd") or 0)
        status = tr.get("status") or "ok"
        if status == "ok":
            ok += 1
        elif status == "suspect":
            suspect += 1
        elif status == "unsupported":
            unsupported += 1
        else:
            failed += 1

        day = datetime.fromtimestamp(tr["created_at"]).date().isoformat() if tr.get("created_at") else None
        if day and day >= cutoff:
            bucket = per_day[day]
            bucket["questions"] += 1
            if tr.get("latency_ms"):
                bucket["latency_sum"] += int(tr["latency_ms"])
                bucket["latency_n"] += 1

    daily = []
    today = datetime.now().date()
    for i in range(days - 1, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        bucket = per_day.get(day, {"questions": 0, "latency_sum": 0, "latency_n": 0})
        daily.append({
            "date": day,
            "questions": bucket["questions"],
            "avg_latency_ms": round(bucket["latency_sum"] / bucket["latency_n"])
            if bucket["latency_n"] else 0,
        })

    recent = [{
        "trace_id": tr["trace_id"],
        "datasource_id": tr["datasource_id"],
        "question": tr["question"],
        "sql": (tr.get("sql") or "")[:200],
        "status": tr.get("status"),
        "latency_ms": tr.get("latency_ms"),
        "cost_usd": tr.get("cost_usd"),
        "created_at": tr.get("created_at"),
        "steps": len(tr.get("steps") or []),
    } for tr in traces[:limit]]

    return {
        "stats": {
            "datasources": len(sources),
            "traces": store.count_traces(),
            "evals": store.count_eval_runs(),
            "tokens": total_tokens,
            "cost_usd": round(total_cost, 6),
            "ok": ok,
            "suspect": suspect,
            "unsupported": unsupported,
            "failed": failed,
        },
        "daily": daily,
        "recent": recent,
        "sources": [{
            "id": s["id"],
            "name": s["name"],
            "tables": [{"name": t["name"], "rows": t["rows"]} for t in s["profile"].get("tables", [])],
            "created_at": s.get("created_at"),
        } for s in sources],
    }


@router.get("/traces/{trace_id}/steps")
def trace_steps(trace_id: str) -> dict:
    trace = store.get_trace(trace_id)
    if not trace:
        return {"ok": False, "detail": "轨迹不存在"}
    steps = trace.get("steps") or []
    for st in steps:
        try:
            st["data"] = json.loads(st["data"]) if isinstance(st.get("data"), str) else st.get("data")
        except Exception:  # noqa: BLE001
            st["data"] = None
    return {
        "ok": True,
        "trace_id": trace_id,
        "question": trace.get("question"),
        "sql": trace.get("sql"),
        "status": trace.get("status"),
        "latency_ms": trace.get("latency_ms"),
        "cost_usd": trace.get("cost_usd"),
        "steps": steps,
    }
