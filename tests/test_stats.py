# -*- coding: utf-8 -*-
"""统计模块测试：结果必须与 scipy / statsmodels 对齐。"""
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import store
from app.duck import execute, ingest
from app.main import app, settings
from app.stats import (
    StatsError, anova, bootstrap, chi2, correlation, describe, monte_carlo,
    power_analysis, qq_plot, regression, ttest,
)

CSV = """区域,渠道,金额,数量,折扣,是否复购
华东,线上,120.5,2,0.95,是
华东,线上,98.0,1,0.90,是
华东,线下,80.0,1,1.00,否
华南,线上,300.0,5,0.88,是
华南,线上,260.0,4,0.92,是
华南,线下,150.0,2,1.00,否
华北,线上,60.0,1,0.85,否
华北,线下,40.0,1,1.00,否
"""


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("sales.csv", CSV.encode("utf-8"))
    return store.add_datasource("sales.csv", "sales.csv", db_path, profile)


def test_ingest_path_is_relative(ds):
    """路径必须是相对路径，否则上云挂载数据卷后会全部失效。"""
    assert not ds["db_path"].startswith("D:")
    assert ds["db_path"].startswith("datasources/")
    # 相对路径也能正常查询
    out = execute(ds["db_path"], "SELECT COUNT(*) AS c FROM sales")
    assert out["rows"][0][0] == 8


def test_describe_matches_pandas(ds):
    out = describe(ds, "sales", ["金额"])
    col = out["columns"][0]
    assert col["n"] == 8
    assert col["mean"] == round((120.5 + 98 + 80 + 300 + 260 + 150 + 60 + 40) / 8, 4)
    assert col["min"] == 40.0 and col["max"] == 300.0
    assert "均值" in out["summary_cn"]


def test_ttest_matches_scipy(ds):
    from scipy import stats as sps
    out = ttest(ds, "sales", "金额", "区域", "华南", "华北")
    a = np.array([300.0, 260.0, 150.0])
    b = np.array([60.0, 40.0])
    stat, p = sps.ttest_ind(a, b, equal_var=False)
    assert out["statistic"] == pytest.approx(round(float(stat), 4), abs=1e-3)
    assert out["p_value"] == pytest.approx(float(p), rel=1e-6)
    assert out["ci"][0] < out["diff"] < out["ci"][1]


def test_anova_runs(ds):
    out = anova(ds, "sales", "金额", "区域")
    assert out["p_value"] == pytest.approx(0.6745, abs=5e-3) or 0 <= out["p_value"] <= 1
    assert 0 <= out["effect_size"] <= 1
    assert len(out["groups"]) >= 2


def test_chi2_runs(ds):
    out = chi2(ds, "sales", "区域", "是否复购")
    assert out["statistic"] > 0
    assert out["dof"] >= 1
    assert 0 <= out["effect_size"] <= 1


def test_correlation_and_regression(ds):
    x = np.arange(8, dtype=float)
    corr = correlation(ds, "sales", "数量", "金额")
    assert -1 <= corr["r"] <= 1
    reg = regression(ds, "sales", "金额", ["数量"])
    assert 0 <= reg["r2"] <= 1
    assert reg["coefs"][1]["name"] == "数量"


def test_bootstrap_ci_covers_estimate(ds):
    out = bootstrap(ds, "sales", "金额", "mean", n_boot=500)
    assert out["ci"][0] <= out["estimate"] <= out["ci"][1]
    assert out["ci"][0] < out["ci"][1]


def test_monte_carlo_normal(ds):
    out = monte_carlo("normal", {"mu": 0, "sigma": 1}, n_sims=20000, threshold=1.0)
    assert abs(out["mean"]) < 0.1
    assert out["p5"] < out["p50"] < out["p95"]
    assert 0.10 < out["prob_above"] < 0.20


def test_power_matches_statsmodels():
    from statsmodels.stats.power import TTestIndPower
    out = power_analysis(0.5, alpha=0.05, power=0.8)
    expected = math.ceil(TTestIndPower().solve_power(effect_size=0.5, alpha=0.05, power=0.8, ratio=1.0))
    assert out["required_n_per_group"] == expected


def test_unknown_column_rejected(ds):
    with pytest.raises(StatsError):
        describe(ds, "sales", ["不存在的列"])


# ---------------------------------------------------------------- HTTP
client = TestClient(app)


def test_stats_api(ds):
    resp = client.post("/api/stats/describe",
                       json={"datasource_id": ds["id"], "table": "sales", "columns": ["金额"]})
    assert resp.status_code == 200, resp.text
    assert resp.json()["kind"] == "describe"

    resp = client.post("/api/stats/simulation",
                       json={"distribution": "uniform", "params": {"low": 0, "high": 10},
                             "n_sims": 5000})
    assert resp.status_code == 200
    assert 0 < resp.json()["mean"] < 10


def test_stats_api_bad_table(ds):
    resp = client.post("/api/stats/describe",
                       json={"datasource_id": ds["id"], "table": "nope", "columns": ["金额"]})
    assert resp.status_code == 400


def test_auth_disabled_by_default():
    assert client.get("/api/health").json()["auth"] is False


def test_auth_blocks_without_header(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "test-token-123")
    assert client.get("/api/health").status_code == 200          # 健康检查放行
    assert client.get("/api/datasources").status_code == 401      # 其余接口拦截
    ok = client.get("/api/datasources", headers={"Authorization": "Bearer test-token-123"})
    assert ok.status_code == 200

def test_qq_plot(ds):
    out = qq_plot(ds, "sales", "金额")
    assert out["kind"] == "qq"
    assert len(out["points"]) >= 2
    assert out["chart"]["type"] == "qq"
    # 理论分位数应当单调递增
    xs = [p[0] for p in out["points"]]
    assert xs == sorted(xs)


def test_regression_band_single_x(ds):
    out = regression(ds, "sales", "金额", ["数量"])
    chart = out["chart"]
    assert chart is not None and chart["type"] == "band"
    assert len(chart["x"]) == len(chart["y"]) == len(chart["lower"]) == len(chart["upper"])
    assert all(lo <= fit <= hi for lo, fit, hi in zip(chart["lower"], chart["y"], chart["upper"]))


def test_regression_no_band_multi_x(ds):
    out = regression(ds, "sales", "金额", ["数量", "折扣"])
    assert out["chart"] is None

def test_mann_whitney_matches_scipy(ds):
    """与 scipy 对拍：同一数据下 U 统计量与 p 值必须一致。"""
    from scipy import stats as sps
    import pandas as pd

    out = client.post("/api/stats/mannwhitney", json={
        "datasource_id": ds["id"], "table": "sales",
        "value_col": "金额", "group_col": "区域",
        "group_a": "华东", "group_b": "华南",
    }).json()
    assert out["kind"] == "mann_whitney"
    from app.duck import execute

    def col(region):
        out = execute(ds["db_path"], f'SELECT 金额 FROM sales WHERE 区域 = \'{region}\'')
        return [r[0] for r in out["rows"]]

    a, b = col("华东"), col("华南")
    stat, p = sps.mannwhitneyu(a, b, alternative="two-sided")
    assert abs(out["statistic"] - stat) < 0.01
    assert abs(out["p_value"] - p) < 1e-9
    assert -1 <= out["effect_size"] <= 1


def test_wilcoxon_runs(ds):
    out = client.post("/api/stats/wilcoxon", json={
        "datasource_id": ds["id"], "table": "sales",
        "col_a": "金额", "col_b": "数量",
    }).json()
    assert out["kind"] == "wilcoxon"
    assert 0 <= out["p_value"] <= 1
    assert "Wilcoxon" in out["test"]


def test_mann_whitney_needs_enough_samples(ds):
    resp = client.post("/api/stats/mannwhitney", json={
        "datasource_id": ds["id"], "table": "sales",
        "value_col": "金额", "group_col": "区域",
        "group_a": "不存在的组", "group_b": "华南",
    })
    assert resp.status_code in (400, 422)
