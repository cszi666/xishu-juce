# -*- coding: utf-8 -*-
"""能力探针：对同一份数据连问 12 个不同难度的问题，看系统实际答成什么样。

    python scripts/capability_probe.py [csv 路径]

结果同时打印到屏幕和 data/capability_report.txt（UTF-8），用于答辩前自检：
哪些问法已经可靠、哪些一定会失败、失败是"拒绝"还是"答错"。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

QUESTIONS = [
    ("简单计数", "一共有多少条订单记录"),
    ("分组聚合", "按区域统计销售金额"),
    ("分组计数", "各渠道的订单数量"),
    ("时间趋势", "每月销售金额的变化趋势"),
    ("排名", "销售额最高的前 5 个品类"),
    ("比率计算", "各区域的销售额占比是多少"),
    ("条件过滤", "只统计线上直营渠道的销售金额"),
    ("去重计数", "一共有多少个不同的客户"),
    ("时间+过滤", "2025 年上半年华东区域的月度销售额"),
    ("复杂计算", "每个客户的平均客单价是多少"),
    ("缺字段（应拒绝）", "各年级的平均成绩是多少"),
    ("多表关联（另一张表）", "各课程的平均成绩是多少"),
]


def main() -> int:
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "demo" / "sales.csv"
    client = TestClient(app)

    up = client.post("/api/datasources",
                     files={"file": (csv_path.name, csv_path.read_bytes(), "text/csv")}).json()
    table = up["tables"][0]
    lines = [
        f"数据文件：{csv_path.name}",
        f"表结构：{table['name']} / {table['rows']} 行 / {len(table['columns'])} 列",
        "",
        f"{'类别':<16}{'状态':<12}{'行数':>4}  {'耗时':>6}  {'自检':<6}  问题",
        "-" * 78,
    ]

    detail = []
    for kind, question in QUESTIONS:
        events = []
        with client.stream("POST", "/api/chat",
                           json={"datasource_id": up["id"], "question": question}) as resp:
            for line in resp.iter_lines():
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
                    if events[-1]["event"] in {"done", "error"}:
                        break
        last = events[-1]
        if last["event"] == "error":
            lines.append(f"{kind:<16}{'错误':<12}{'-':>4}  {'-':>6}  {question}")
            detail.append({"kind": kind, "question": question, "status": "error",
                           "message": last["data"]["message"], "sql": None, "rows": []})
            continue
        data = last["data"]
        status = data.get("status", "ok")
        label = {"ok": "已作答", "unsupported": "拒绝作答"}.get(status, status)
        vlevel = (data.get("verification") or {}).get("level", "-")
        lines.append(f"{kind:<16}{label:<12}{data['row_count']:>4}  {data['latency_ms']:>4}ms  {vlevel:<6}  {question}")
        detail.append({"kind": kind, "question": question, "status": status,
                       "sql": data["sql"], "rows": data["rows"][:3],
                       "columns": data["columns"], "attempts": data["attempts"],
                       "verification": (data.get("verification") or {}).get("level"),
                       "findings": [f["code"] for f in (data.get("verification") or {}).get("findings", [])],
                       "explanation": data["explanation"]})

    lines.append("")
    for d in detail:
        lines.append(f"### {d['kind']}｜{d['question']}")
        lines.append(f"  状态：{d['status']}  attempts={d.get('attempts')}")
        if d.get("sql"):
            lines.append(f"  SQL ：{d['sql']}")
            lines.append(f"  列  ：{d.get('columns')}")
            lines.append(f"  前3行：{d['rows']}")
        else:
            lines.append(f"  说明：{d.get('explanation') or d.get('message')}")

    text = "\n".join(lines)
    out = ROOT / "data" / "capability_report.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
