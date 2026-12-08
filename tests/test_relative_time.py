# -*- coding: utf-8 -*-
"""相对时间（近 N 天）与澄清机制。"""
import pytest

from app import store
from app.duck import execute, ingest
from app.guard import validate
from app.nl2sql import run_pipeline

CSV = """下单日期,区域,金额
2026-11-01,华东,100
2026-11-20,华南,200
2026-12-05,华东,300
2026-12-07,华北,400
"""

REL_SQL = (
    'SELECT CAST("下单日期" AS DATE) AS "日期", SUM(CAST("金额" AS DOUBLE)) AS "合计" '
    'FROM sales WHERE CAST("下单日期" AS DATE) >= current_date - INTERVAL 30 DAY '
    "GROUP BY 1 ORDER BY 1"
)


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("sales.csv", CSV.encode("utf-8"))
    return store.add_datasource("sales.csv", "sales.csv", db_path, profile)


def test_guard_allows_relative_interval(ds):
    """current_date 与 INTERVAL 不能被护栏拦掉。"""
    result = validate(REL_SQL, ["sales"])
    assert result["ok"], result["reason"]


def test_relative_interval_executes():
    db_path, _ = ingest("rel.csv", CSV.encode("utf-8"))
    out = execute(db_path, REL_SQL.replace("sales", '"rel"'))
    assert "columns" in out and out["row_count"] >= 0


def test_mock_generates_relative_filter(ds):
    answer = run_pipeline(ds, "近 30 天的销售趋势")
    # 护栏会把 INTERVAL 30 DAY 规范化成 INTERVAL '30' DAY
    assert "INTERVAL" in answer["sql"].upper() and "30" in answer["sql"]
    assert answer["status"] in {"ok", "suspect"}


def test_vague_question_gets_clarification(ds):
    answer = run_pipeline(ds, "做个数据分析")
    assert answer["status"] == "clarify"
    assert answer["rows"] == []
    assert "想看" in answer["explanation"] or "建议" in answer["explanation"]
    # 澄清回答应给出可点击的候选问题
    assert len(answer.get("suggestions") or []) >= 2


def test_specific_question_never_clarifies(ds):
    answer = run_pipeline(ds, "各区域的金额合计")
    assert answer["status"] != "clarify"
