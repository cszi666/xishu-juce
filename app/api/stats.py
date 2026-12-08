# -*- coding: utf-8 -*-
"""统计接口：描述统计、假设检验、相关回归、重抽样、模拟、功效分析。

所有接口共用一套返回结构：
    {kind, ..., summary_cn, chart, warnings}
`summary_cn` 是给用户看的中文结论，`chart` 是前端可直接渲染的图表描述。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import store
from app.stats import (
    StatsError, anova, bootstrap, chi2, correlation, describe, mann_whitney,
    monte_carlo, power_analysis, qq_plot, regression, ttest, wilcoxon,
)

router = APIRouter(prefix="/stats", tags=["stats"])


class DescribeReq(BaseModel):
    datasource_id: str
    table: str
    columns: list[str] = Field(min_length=1, max_length=10)


class TTestReq(BaseModel):
    datasource_id: str
    table: str
    value_col: str
    group_col: str
    group_a: str
    group_b: str


class AnovaReq(BaseModel):
    datasource_id: str
    table: str
    value_col: str
    group_col: str
    max_groups: int = 10


class Chi2Req(BaseModel):
    datasource_id: str
    table: str
    row_col: str
    col_col: str


class CorrReq(BaseModel):
    datasource_id: str
    table: str
    x: str
    y: str
    method: str = "pearson"


class RegReq(BaseModel):
    datasource_id: str
    table: str
    y: str
    xs: list[str] = Field(min_length=1, max_length=6)


class BootstrapReq(BaseModel):
    datasource_id: str
    table: str
    column: str
    statistic: str = "mean"
    n_boot: int = 1000
    confidence: float = 0.95


class SimulationReq(BaseModel):
    distribution: str = "normal"
    params: dict = Field(default_factory=dict)
    n_sims: int = 100000
    seed: int = 42
    threshold: float | None = None


class PowerReq(BaseModel):
    effect_size: float
    alpha: float = 0.05
    power: float = 0.8
    n_per_group: int | None = None


class PairedReq(BaseModel):
    datasource_id: str
    table: str
    col_a: str
    col_b: str


class QQReq(BaseModel):
    datasource_id: str
    table: str
    column: str


def _ds(ds_id: str) -> dict:
    ds = store.get_datasource(ds_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")
    return ds


def _run(fn, *args, **kwargs) -> dict:
    try:
        return fn(*args, **kwargs)
    except StatsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"统计计算失败：{exc}") from exc


@router.post("/describe")
def api_describe(req: DescribeReq) -> dict:
    return _run(describe, _ds(req.datasource_id), req.table, req.columns)


@router.post("/ttest")
def api_ttest(req: TTestReq) -> dict:
    return _run(ttest, _ds(req.datasource_id), req.table, req.value_col,
                req.group_col, req.group_a, req.group_b)


@router.post("/anova")
def api_anova(req: AnovaReq) -> dict:
    return _run(anova, _ds(req.datasource_id), req.table, req.value_col,
                req.group_col, req.max_groups)


@router.post("/chi2")
def api_chi2(req: Chi2Req) -> dict:
    return _run(chi2, _ds(req.datasource_id), req.table, req.row_col, req.col_col)


@router.post("/correlation")
def api_correlation(req: CorrReq) -> dict:
    return _run(correlation, _ds(req.datasource_id), req.table, req.x, req.y, req.method)


@router.post("/regression")
def api_regression(req: RegReq) -> dict:
    return _run(regression, _ds(req.datasource_id), req.table, req.y, req.xs)


@router.post("/bootstrap")
def api_bootstrap(req: BootstrapReq) -> dict:
    return _run(bootstrap, _ds(req.datasource_id), req.table, req.column,
                req.statistic, req.n_boot, req.confidence)


@router.post("/simulation")
def api_simulation(req: SimulationReq) -> dict:
    return _run(monte_carlo, req.distribution, req.params, req.n_sims,
                req.seed, req.threshold)


@router.post("/power")
def api_power(req: PowerReq) -> dict:
    return _run(power_analysis, req.effect_size, req.alpha, req.power, req.n_per_group)


@router.post("/qq")
def api_qq(req: QQReq) -> dict:
    return _run(qq_plot, _ds(req.datasource_id), req.table, req.column)


@router.post("/mannwhitney")
def api_mannwhitney(req: TTestReq) -> dict:
    return _run(mann_whitney, _ds(req.datasource_id), req.table, req.value_col,
                req.group_col, req.group_a, req.group_b)


@router.post("/wilcoxon")
def api_wilcoxon(req: PairedReq) -> dict:
    return _run(wilcoxon, _ds(req.datasource_id), req.table, req.col_a, req.col_b)