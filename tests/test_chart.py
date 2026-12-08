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


def test_map_for_province_column():
    spec = recommend(["省份", "金额"], [["上海", 100.0], ["广东", 200.0]], "各省金额")
    assert spec["type"] == "map"
    assert spec["x"] == "省份"


def test_non_province_stays_bar():
    spec = recommend(["区域", "金额"], [["华东", 100.0], ["华南", 200.0]], "各区域金额")
    assert spec["type"] in {"bar", "pie"}


def test_map_preference_detected():
    assert detect_preference("用地图展示各直辖市金额") == "map"


def test_province_detection():
    from app.chart import looks_like_provinces
    assert looks_like_provinces(["上海", "广东", "内蒙古"])
    assert not looks_like_provinces(["华东", "华南", "华北"])


def test_city_column_recommends_map():
    spec = recommend(["城市", "金额"], [["广州", 100.0], ["深圳", 200.0], ["上海", 50.0]], "各城市金额")
    assert spec["type"] == "map"


def test_city_to_province_mapping():
    from app.chart import city_to_province
    assert city_to_province("广州") == "广东"
    assert city_to_province("上海市") == "上海"
    assert city_to_province("不存在的城市") is None


def test_pipeline_city_question_returns_map():
    from app import store
    from app.duck import ingest
    from app.nl2sql import reset_context, run_pipeline

    csv = "城市,金额\n广州,100\n深圳,200\n上海,50\n"
    db, profile = ingest("map_city.csv", csv.encode("utf-8"))
    ds = store.add_datasource("map_city.csv", "map_city.csv", db, profile)
    reset_context()
    answer = run_pipeline(ds, "各城市的金额")
    assert (answer.get("chart") or {}).get("type") == "map", answer.get("chart")


def test_map_preference_keeps_first_metric_only():
    spec = recommend(["城市", "金额", "订单数"], [["广州", 1.0, 2], ["深圳", 2.0, 3]], "各城市", preferred="map")
    assert spec["type"] == "map"
    assert spec["y"] == ["金额"]
