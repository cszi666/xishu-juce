# -*- coding: utf-8 -*-
"""验证层测试：把实测中"答了但答错"的几类问题固化下来。"""
import pytest

from app import store
from app.duck import ingest
from app.nl2sql import run_pipeline
from app.verify import verify

CSV = """区域,渠道,金额,数量
华东,线上,120.5,2
华南,线上,300.0,5
华北,线下,80.0,1
"""


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("sales.csv", CSV.encode("utf-8"))
    return store.add_datasource("sales.csv", "sales.csv", db_path, profile)


def _result(rows: int) -> dict:
    return {"row_count": rows, "columns": ["a"], "rows": [], "truncated": False, "duration_ms": 1}


SUM_SQL = 'SELECT "区域", SUM("金额") FROM sales GROUP BY 1'


def test_clean_query_passes(ds):
    out = verify(ds, SUM_SQL, _result(3), "各区域的销售金额")
    assert out["level"] == "ok", out["findings"]


def test_ratio_intent_without_division(ds):
    out = verify(ds, SUM_SQL, _result(3), "各区域的销售额占比是多少")
    assert out["level"] == "warn"
    assert any(f["code"] == "INTENT_RATIO" for f in out["findings"])


def test_filter_intent_without_where(ds):
    out = verify(ds, SUM_SQL, _result(3), "只统计线上渠道的销售金额")
    assert any(f["code"] == "INTENT_FILTER" for f in out["findings"])


def test_distinct_intent_without_distinct(ds):
    out = verify(ds, SUM_SQL, _result(3), "一共有多少个不同的客户")
    assert any(f["code"] == "INTENT_DISTINCT" for f in out["findings"])


def test_missing_field_blocks(ds):
    sql = 'SELECT "区域", SUM("金额") FROM sales GROUP BY 1'
    out = verify(ds, sql, _result(3), "各渠道的平均客单价是多少")
    assert out["level"] == "block"
    assert any(f["code"] == "FIELD_MISSING" for f in out["findings"])


def test_value_missing_warns(ds):
    out = verify(ds, SUM_SQL, _result(3), "华东区域的销售金额是多少")
    assert any(f["code"] == "VALUE_MISSING" for f in out["findings"])


def test_empty_result_warns(ds):
    out = verify(ds, SUM_SQL, _result(0), "各区域的销售金额")
    assert any(f["code"] == "EMPTY_RESULT" for f in out["findings"])


def test_pipeline_attaches_verification(ds):
    """占比问题：mock 只会求和，验证层必须给出警告并写进 explanation。"""
    answer = run_pipeline(ds, "各区域的销售额占比是多少")
    assert answer["verification"]["level"] in {"warn", "block"}
    assert "⚠" in answer["explanation"]
    assert any(step["stage"] == "verify" for step in answer["steps"])


def test_pipeline_clean_question_stays_ok(ds):
    answer = run_pipeline(ds, "各区域的销售金额")
    assert answer["status"] == "ok"
    assert answer["verification"]["level"] == "ok"
