# -*- coding: utf-8 -*-
"""数据概览问题（"这些数据代表什么"）不应走 SQL，而应解释结构 + 给预览。"""
import pytest

from app import store
from app.duck import ingest
from app.nl2sql import is_overview_question, run_pipeline

CSV = """订单编号,总金额,收货地址
1,178.8,上海
2,99.0,北京
3,258.5,广东
4,15.0,上海
"""


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("tmall_mini.csv", CSV.encode("utf-8"))
    return store.add_datasource("tmall_mini.csv", "tmall_mini.csv", db_path, profile)


@pytest.mark.parametrize("q", [
    "这些数据代表什么",
    "这份数据是什么",
    "数据概况",
    "有哪些字段",
    "能分析什么",
])
def test_overview_intent_detected(q):
    assert is_overview_question(q) is True


@pytest.mark.parametrize("q", [
    "各收货地址的总金额",
    "一共有多少条订单",
    "总金额的平均值是多少",
])
def test_normal_questions_not_overview(q):
    assert is_overview_question(q) is False


def test_overview_answer_has_preview_and_explanation(ds):
    answer = run_pipeline(ds, "这些数据代表什么")
    assert answer["status"] == "overview"
    assert answer["sql"] == ""
    assert answer["chart"] is None
    assert answer["columns"] == ["订单编号", "总金额", "收货地址"]
    assert 1 <= answer["row_count"] <= 8          # 预览行
    assert "总金额" in answer["explanation"] or "结构化数据" in answer["explanation"]
    assert any(step["stage"] == "profile" for step in answer["steps"])
    # 概览模式不执行 SQL，也不应被判为可疑
    assert answer["verification"]["level"] == "ok"


def test_overview_trace_saved(ds):
    answer = run_pipeline(ds, "这份数据是什么意思")
    trace = store.get_trace(answer["trace_id"])
    assert trace["status"] == "overview"


def test_normal_question_still_goes_sql(ds):
    answer = run_pipeline(ds, "各收货地址的总金额")
    assert answer["status"] != "overview"
    assert answer["sql"]


@pytest.mark.parametrize("q", ["这张表是什么", "这表是干啥的", "这份数据是啥", "这个表格什么意思"])
def test_overview_paraphrases(q):
    assert is_overview_question(q) is True


@pytest.mark.parametrize("q", ["这张表里华东有多少", "各区域的金额", "一共有多少行"])
def test_data_questions_not_overview(q):
    assert is_overview_question(q) is False


def test_overview_paraphrase_with_le(ds):
    assert run_pipeline(ds, "数据代表了什么")["status"] == "overview"
