# -*- coding: utf-8 -*-
"""会话上下文：澄清后的"都行"、追问改写、历史记录。"""
import pytest

from app import store
from app.duck import ingest
from app.nl2sql import _HISTORY, _PENDING, reset_context, run_pipeline

CSV = """区域,渠道,金额
华东,线上直营,100
华南,线下门店,200
华北,线上直营,300
华东,分销,400
"""


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("ctx_sales.csv", CSV.encode("utf-8"))
    return store.add_datasource("ctx_sales.csv", "ctx_sales.csv", db_path, profile)


@pytest.fixture(autouse=True)
def clean():
    reset_context()
    yield
    reset_context()


def test_clarify_then_accept_runs_first_suggestion(ds):
    """"做个数据分析"→澄清；回"都行"应直接按建议执行，而不是再问一次。"""
    first = run_pipeline(ds, "做个数据分析")
    assert first["status"] == "clarify"
    assert first["suggestions"]

    second = run_pipeline(ds, "都行")
    assert second["status"] != "clarify"
    assert second["effective_question"] == first["suggestions"][0]


def test_history_recorded_after_success(ds):
    run_pipeline(ds, "各区域的金额合计")
    hist = _HISTORY.get(ds["id"]) or []
    assert hist and hist[-1]["sql"]


def test_clarify_stores_pending(ds):
    run_pipeline(ds, "做个数据分析")
    assert _PENDING.get(ds["id"])


def test_followup_keeps_original_question_in_trace(ds):
    answer = run_pipeline(ds, "各区域的金额合计")
    assert answer["question"] == "各区域的金额合计"
    assert answer["effective_question"] == "各区域的金额合计"


def test_overview_question_not_rewritten(ds):
    run_pipeline(ds, "各区域的金额合计")
    answer = run_pipeline(ds, "这些数据代表什么")
    assert answer["status"] == "overview"
    assert answer["effective_question"] == "这些数据代表什么"


def test_gibberish_input_gets_friendly_clarify(ds):
    answer = run_pipeline(ds, "????????")
    assert answer["status"] == "clarify"
    assert "没看懂" in answer["explanation"]
    assert answer["suggestions"]
    assert answer["cost_usd"] == 0.0


def test_chart_followup_with_polite_phrasing(ds):
    """“能否在原来表中用总金额字段制作一个柱状图？”应沿用上一轮口径出图。"""
    run_pipeline(ds, "总金额多少")
    answer = run_pipeline(ds, "能否在原来表中用总金额字段制作一个柱状图？")
    assert answer["status"] in {"ok", "suspect"}
    assert (answer.get("chart") or {}).get("type") == "bar"


def test_write_request_is_refused_with_explanation(ds):
    answer = run_pipeline(ds, "更改表中数据")
    assert answer["status"] == "unsupported"
    assert "只读" in answer["explanation"]
    assert answer["cost_usd"] == 0.0


def test_normal_question_not_treated_as_write(ds):
    assert run_pipeline(ds, "各区域的金额")["status"] not in {"unsupported"}


def test_cross_dataset_is_explained(ds):
    answer = run_pipeline(ds, "这个数据和t8_single_row.csv的区别")
    assert answer["status"] == "unsupported"
    assert "一次只能分析一个数据源" in answer["explanation"]


def test_generic_chart_followup(ds):
    run_pipeline(ds, "各区域的金额")
    answer = run_pipeline(ds, "能用图来表示而非表吗？")
    assert answer["status"] in {"ok", "suspect"}
    assert (answer.get("chart") or {}).get("type")


def test_forecast_question_explains_boundary(ds):
    answer = run_pipeline(ds, "接下来这个数据会往哪里走？")
    assert answer["status"] == "clarify"
    assert "不预测未来" in answer["explanation"]
    assert answer["suggestions"]


def test_acknowledgement_is_polite(ds):
    answer = run_pipeline(ds, "OK")
    assert answer["status"] == "clarify"
    assert "收到" in answer["explanation"]
    assert answer["cost_usd"] == 0.0


def test_axis_question_explains_last_chart(ds):
    first = run_pipeline(ds, "各区域的金额")
    spec = first.get("chart") or {}
    answer = run_pipeline(ds, "横纵坐标分别表示什么")
    assert answer["status"] == "clarify"
    assert "横轴" in answer["explanation"] and "纵轴" in answer["explanation"]
    assert spec.get("x") in answer["explanation"]


def test_axis_question_without_chart(ds):
    answer = run_pipeline(ds, "横轴是什么意思")
    assert answer["status"] == "clarify"
    assert "还没有生成过图表" in answer["explanation"]


def test_stats_explain_branch(ds):
    answer = run_pipeline(ds, "【统计分析】方差分析：p = 0.11，无显著差异")
    assert answer["status"] == "explain"
    assert answer["rows"] == []
    assert "方差分析" in answer["explanation"]


def test_stats_explain_needs_marker(ds):
    assert run_pipeline(ds, "解释一下方差分析")["status"] != "explain"
