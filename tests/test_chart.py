# -*- coding: utf-8 -*-
"""图表推荐与"用户点名图表类型"的测试。"""
from app.chart import detect_preference, recommend

MONTHS = [["2026-01-01", 120.0], ["2026-02-01", 90.0], ["2026-03-01", 150.0]]
REGIONS = [["华东", 120.0], ["华南", 90.0], ["华北", 150.0]]


def test_detect_preference():
    assert detect_preference("用饼图展示各区域金额") == "pie"
    assert detect_preference("改成柱状图") == "bar"
    assert detect_preference("画个折线图看看趋势") == "line"
    assert detect_preference("各区域的金额是多少") is None


def test_default_is_line_for_time_series():
    spec = recommend(["月份", "金额"], MONTHS, "每月金额")
    assert spec["type"] == "line"


def test_preference_overrides_default():
    spec = recommend(["月份", "金额"], MONTHS, "每月金额", preferred="bar")
    assert spec["type"] == "bar"


def test_pie_when_requested():
    spec = recommend(["区域", "金额"], REGIONS, "各区域金额", preferred="pie")
    assert spec["type"] == "pie"


def test_pie_falls_back_when_too_many_categories():
    many = [[f"类{i}", float(i)] for i in range(30)]
    spec = recommend(["类别", "金额"], many, "各分类金额", preferred="pie")
    assert spec["type"] != "pie"          # 类别太多，不做饼图


def test_empty_result_returns_none():
    assert recommend(["a"], [], "空结果") is None
