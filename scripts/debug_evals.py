# -*- coding: utf-8 -*-
"""诊断：对失败用例打印生成 SQL、标准 SQL 与两个结果集。"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("SQLENS_DATA_DIR", str(ROOT / ".testdata" / "probe2"))

from app import store  # noqa: E402
from app.duck import execute, ingest  # noqa: E402
from app.guard import validate  # noqa: E402
from app.nl2sql import run_pipeline  # noqa: E402

OUT = ROOT / "probe_out.txt"
lines: list[str] = []


def log(msg) -> None:
    lines.append(str(msg))
    OUT.write_text("\n".join(lines), encoding="utf-8")


csv_path = ROOT / "data" / "demo" / "sales.csv"
db_path, profile = ingest("sales.csv", csv_path.read_bytes())
ds = store.add_datasource("sales.csv", "sales.csv", db_path, profile)
tables = [t["name"] for t in profile["tables"]]

cases = [json.loads(line) for line in (ROOT / "evalsets" / "demo_evalset.jsonl").read_text("utf-8").splitlines() if line.strip()]
for case in cases:
    if "sales" not in case["gold_sql"]:
        continue
    try:
        ans = run_pipeline(ds, case["question"])
        g = validate(case["gold_sql"], tables)
        gold = execute(db_path, g["sql"])
        same = sorted(tuple(round(v, 4) if isinstance(v, float) else v for v in r) for r in ans["rows"]) == \
            sorted(tuple(round(v, 4) if isinstance(v, float) else v for v in r) for r in gold["rows"])
        if not same:
            log(f"\n### {case['question']}")
            log(f"gen : {ans['sql']}")
            log(f"gold: {case['gold_sql']}")
            log(f"gen rows ({len(ans['rows'])}): {ans['rows'][:3]}")
            log(f"gold rows ({len(gold['rows'])}): {gold['rows'][:3]}")
    except Exception as exc:  # noqa: BLE001
        log(f"\n### {case['question']} -> ERROR {type(exc).__name__}: {exc}")
log("\n--- done")
