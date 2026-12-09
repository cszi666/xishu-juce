# -*- coding: utf-8 -*-
"""为任意数据源自动生成评测用例。

用途：评测集是给 tmall/sales/courses 写好的，换成自己的数据就对不上了。
这里按真实字段生成一批"有标准答案"的题目（SQL 直接可执行），
让评测对任何数据源都能跑出非零结果。

生成规则（每条都会实际执行一遍，失败的丢弃）：
- 行数：COUNT(*)
- 数值列：均值 / 合计 / 最大值
- 低基数列：分组计数
- 时间列：按天计数
- 低基数列 × 数值列：分组求和
"""
from __future__ import annotations

import json
from pathlib import Path

from app import store
from app.config import get_settings
from app.duck import QueryError, execute
from app.guard import validate

NUMERIC_HINTS = ("INT", "DOUBLE", "DECIMAL", "REAL", "NUMERIC", "BIGINT", "FLOAT")
DATE_HINTS = ("DATE", "TIMESTAMP")


def _numeric(cols: list[dict]) -> list[dict]:
    out = []
    for c in cols:
        if not any(h in str(c.get("type", "")).upper() for h in NUMERIC_HINTS):
            continue
        name = c["name"]
        if any(k in name.lower() for k in ("编号", "序号", "id", "代码", "单号")):
            continue          # ID 类字段求和无意义
        out.append(c)
    return out


def _cats(cols: list[dict], numeric_names: set[str]) -> list[dict]:
    out = []
    for c in cols:
        if c["name"] in numeric_names:
            continue
        if any(h in str(c.get("type", "")).upper() for h in DATE_HINTS):
            continue
        d = c.get("distinct")
        if d is not None and 1 < d <= 30:
            out.append(c)
    return out


def _dates(cols: list[dict]) -> list[dict]:
    return [c for c in cols if any(h in str(c.get("type", "")).upper() for h in DATE_HINTS)]


def generate_cases(ds: dict, limit: int = 20) -> list[dict]:
    """按数据源结构生成并校验用例。"""
    cases: list[dict] = []
    for table in ds["profile"].get("tables", []):
        tname = table["name"]
        cols = table.get("columns", [])
        nums = _numeric(cols)
        num_names = {c["name"] for c in nums}
        cats = _cats(cols, num_names)
        dates = _dates(cols)

        def add(question: str, gold: str, group: str) -> None:
            check = validate(gold, [tname])
            if not check["ok"]:
                return
            try:
                execute(ds["db_path"], check["sql"])
            except (QueryError, Exception):  # noqa: BLE001
                return
            cases.append({"question": question, "gold_sql": gold, "group": group,
                          "table": tname, "source": "auto"})

        add(f"表 {tname} 一共有多少行数据", f'SELECT COUNT(*) FROM "{tname}"', "单表聚合")

        for c in nums[:3]:
            name = c["name"]
            add(f"「{name}」的平均值是多少", f'SELECT ROUND(AVG("{name}"), 2) FROM "{tname}"', "单表聚合")
            add(f"「{name}」的合计是多少", f'SELECT ROUND(SUM("{name}"), 2) FROM "{tname}"', "单表聚合")
            add(f"「{name}」的最大值是多少", f'SELECT ROUND(MAX("{name}"), 2) FROM "{tname}"', "单表聚合")

        for c in cats[:3]:
            name = c["name"]
            add(f"各「{name}」的记录数", f'SELECT "{name}", COUNT(*) FROM "{tname}" GROUP BY 1 ORDER BY 2 DESC LIMIT 50',
                "分组聚合")
            if nums:
                n = nums[0]["name"]
                add(f"各「{name}」的「{n}」合计",
                    f'SELECT "{name}", ROUND(SUM("{n}"), 2) FROM "{tname}" GROUP BY 1 ORDER BY 2 DESC LIMIT 50',
                    "分组聚合")

        for c in dates[:1]:
            name = c["name"]
            add(f"「{name}」按天的记录数",
                f'SELECT CAST("{name}" AS DATE) AS "日期", COUNT(*) FROM "{tname}" GROUP BY 1 ORDER BY 1 LIMIT 60',
                "时间序列")

        if len(cases) >= limit:
            break
    return cases[:limit]


def case_file(ds_id: str) -> Path:
    """每个数据源一份生成的用例文件，放在数据目录里，不进仓库。"""
    return Path(get_settings().data_dir) / "evalsets" / f"{ds_id}.jsonl"


def save_cases(ds_id: str, cases: list[dict]) -> Path:
    path = case_file(ds_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cases) + "\n",
                    encoding="utf-8")
    return path


def load_generated(ds_id: str) -> list[dict]:
    path = case_file(ds_id)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def autogen(ds_id: str, limit: int = 20) -> dict:
    ds = store.get_datasource(ds_id)
    if not ds:
        raise ValueError("数据源不存在")
    cases = generate_cases(ds, limit)
    save_cases(ds_id, cases)
    return {"datasource_id": ds_id, "generated": len(cases),
            "groups": sorted({c["group"] for c in cases}),
            "sample": cases[:3]}
