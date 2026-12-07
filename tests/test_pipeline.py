# -*- coding: utf-8 -*-
"""端到端：上传 → 剖析 → 提问 → SQL → 结果 → 图表 → 轨迹。"""
import csv
import io

import pytest

from app import store
from app.duck import ingest
from app.nl2sql import run_pipeline

SALES_HEADER = ["订单号", "下单日期", "区域", "渠道", "品类", "数量", "金额", "客户编号"]


def make_sales_csv(n: int = 200) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(SALES_HEADER)
    regions = ["华东", "华南", "华北"]
    channels = ["线上直营", "线下门店"]
    categories = ["家电", "数码"]
    for i in range(n):
        writer.writerow([f"SO{i:04d}", f"2026-0{1 + i % 3}-05", regions[i % 3], channels[i % 2],
                         categories[i % 2], 1 + i % 3, round(99.5 + i, 2), f"C{i:04d}"])
    return buf.getvalue().encode("utf-8")


@pytest.fixture()
def ds():
    db_path, profile = ingest("sales.csv", make_sales_csv())
    return store.add_datasource("sales.csv", "sales.csv", db_path, profile)


def test_ingest_profiles_schema(ds):
    tables = ds["profile"]["tables"]
    assert len(tables) == 1
    table = tables[0]
    assert table["name"] == "sales"
    assert table["rows"] == 200
    names = [c["name"] for c in table["columns"]]
    assert "金额" in names and "区域" in names
    amount = next(c for c in table["columns"] if c["name"] == "金额")
    assert amount["type"].upper().startswith("DOUBLE")
    region = next(c for c in table["columns"] if c["name"] == "区域")
    assert region["distinct"] == 3
    assert region["samples"]


def test_pipeline_returns_sql_result_and_chart(ds):
    answer = run_pipeline(ds, "按区域统计销售金额")
    assert answer["attempts"] == 1
    assert "GROUP BY" in answer["sql"].upper()
    assert answer["row_count"] == 3
    assert answer["chart"]["type"] in {"bar", "pie", "line"}
    assert answer["chart"]["x"] == "类别"
    stages = {step["stage"] for step in answer["steps"]}
    assert {"retrieve", "generate", "validate", "execute", "chart"} <= stages
    assert answer["trace_id"].startswith("tr_")
    trace = store.get_trace(answer["trace_id"])
    assert trace and trace["status"] == "ok"


def test_pipeline_repairs_bad_sql(ds):
    answer = run_pipeline(ds, "重试演示：各区域的销售金额")
    assert answer["attempts"] == 2
    assert answer["row_count"] > 0


def test_count_question(ds):
    answer = run_pipeline(ds, "一共有多少条订单记录")
    assert answer["row_count"] == 1
    assert answer["rows"][0][0] == 200


def test_trend_question(ds):
    answer = run_pipeline(ds, "每月销售金额的变化趋势")
    assert answer["row_count"] >= 1
    assert answer["chart"]["type"] == "line"


def test_unknown_dimension_is_refused(ds):
    """问一个 schema 里没有的维度，应该明确拒绝，而不是拿别的列硬凑。"""
    answer = run_pipeline(ds, "各年级的平均成绩是多少")
    assert answer["status"] == "unsupported"
    assert answer["rows"] == []
    assert answer["sql"] is None
    assert "年级" in answer["explanation"]
    assert any(step["stage"] == "clarify" for step in answer["steps"])


def test_known_dimension_still_answers(ds):
    answer = run_pipeline(ds, "各区域的订单数量")
    assert answer.get("status") != "unsupported"
    assert answer["row_count"] == 3
