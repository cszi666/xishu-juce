# -*- coding: utf-8 -*-
"""统计与模拟：把"数据能说明什么"变成可对标的数字。

设计原则：
1. 每个函数只做一件事，返回统一结构（指标 + 中文结论 + 图表 + 警告）；
2. 所有结论都带不确定性（p 值、置信区间、效应量），并且**解释里不许出现因果表述**；
3. 结果与 scipy / statsmodels 逐项对齐，便于测试与论文引用。
"""
from __future__ import annotations

import math
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import stats as sps

from app.duck import resolve_db_path

MAX_ROWS = 200_000


class StatsError(Exception):
    pass


# ---------------------------------------------------------------- 取数
def _q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def load_frame(ds: dict, table: str, columns: list[str]) -> pd.DataFrame:
    tables = {t["name"]: t for t in ds["profile"]["tables"]}
    if table not in tables:
        raise StatsError(f"表 {table} 不在该数据源中")
    known = {c["name"] for c in tables[table]["columns"]}
    missing = [c for c in columns if c not in known]
    if missing:
        raise StatsError(f"字段不存在：{', '.join(missing)}")

    sql = f'SELECT {", ".join(_q(c) for c in columns)} FROM {_q(table)}'
    conn = duckdb.connect(str(resolve_db_path(ds["db_path"])), read_only=True)
    try:
        df = conn.execute(sql).df()
    except Exception as exc:  # noqa: BLE001
        raise StatsError(f"读取数据失败：{exc}") from exc
    finally:
        conn.close()

    if len(df) > MAX_ROWS:
        df = df.head(MAX_ROWS)
    return df


def _numeric(series: pd.Series, name: str) -> pd.Series:
    out = pd.to_numeric(series, errors="coerce").dropna()
    if out.empty:
        raise StatsError(f"字段 {name} 没有可用的数值")
    return out


def _p_text(p: float) -> str:
    if p < 1e-4:
        return "p < 0.0001"
    return f"p = {p:.4f}"


def _warnings(n: int, groups: list[int] | None = None) -> list[str]:
    w = []
    if n < 30:
        w.append(f"样本量偏小（n={n}），结论不稳定，建议补充数据。")
    if groups:
        low, high = min(groups), max(groups)
        if low and high / low >= 3:
            w.append(f"各组样本量差异较大（{low} vs {high}），可能影响检验效力。")
    return w


# ---------------------------------------------------------------- 描述统计
def describe(ds: dict, table: str, columns: list[str]) -> dict:
    df = load_frame(ds, table, columns)
    rows = []
    for col in columns:
        s = pd.to_numeric(df[col], errors="coerce")
        valid = s.dropna()
        if valid.empty:
            rows.append({"name": col, "n": 0, "note": "非数值或全为空"})
            continue
        rows.append({
            "name": col,
            "n": int(valid.size),
            "missing": int(s.isna().sum()),
            "mean": round(float(valid.mean()), 4),
            "std": round(float(valid.std(ddof=1)) if valid.size > 1 else 0.0, 4),
            "min": round(float(valid.min()), 4),
            "q1": round(float(valid.quantile(0.25)), 4),
            "median": round(float(valid.median()), 4),
            "q3": round(float(valid.quantile(0.75)), 4),
            "max": round(float(valid.max()), 4),
            "skew": round(float(valid.skew()) if valid.size > 2 else 0.0, 4),
            "kurtosis": round(float(valid.kurtosis()) if valid.size > 3 else 0.0, 4),
            "cv": round(float(valid.std(ddof=1) / valid.mean()), 4)
            if valid.size > 1 and valid.mean() else None,
        })

    usable = [r for r in rows if r.get("n")]
    summary = "；".join(
        f"{r['name']} 均值 {r['mean']}、中位数 {r['median']}、标准差 {r['std']}"
        for r in usable
    ) or "没有可统计的数值列"

    chart = None
    if usable:
        chart = {
            "type": "bar",
            "title": "集中趋势与离散程度",
            "x_name": "指标",
            "y_name": "数值",
            "categories": ["均值", "中位数", "标准差"],
            "series": [{"name": r["name"],
                        "data": [r["mean"], r["median"], r["std"]]} for r in usable[:4]],
        }

    return {
        "kind": "describe",
        "table": table,
        "n": int(len(df)),
        "columns": rows,
        "summary_cn": summary,
        "chart": chart,
        "warnings": _warnings(len(df)),
    }


# ---------------------------------------------------------------- 假设检验
def _group_series(df: pd.DataFrame, value_col: str, group_col: str) -> tuple[pd.Series, pd.Series]:
    values = pd.to_numeric(df[value_col], errors="coerce")
    groups = df[group_col].astype("string")
    mask = values.notna() & groups.notna()
    return values[mask], groups[mask]


def ttest(ds: dict, table: str, value_col: str, group_col: str,
          group_a: str, group_b: str) -> dict:
    df = load_frame(ds, table, [value_col, group_col])
    values, groups = _group_series(df, value_col, group_col)
    a = values[groups == str(group_a)]
    b = values[groups == str(group_b)]
    if len(a) < 2 or len(b) < 2:
        raise StatsError(f"两组样本量不足（{len(a)} / {len(b)}）")

    stat, p = sps.ttest_ind(a, b, equal_var=False)
    n1, n2 = len(a), len(b)
    s1, s2 = a.std(ddof=1), b.std(ddof=1)
    pooled = math.sqrt(((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2))
    d = float((a.mean() - b.mean()) / pooled) if pooled else 0.0
    se = math.sqrt(s1 ** 2 / n1 + s2 ** 2 / n2)
    df_ = (se ** 4) / ((s1 ** 2 / n1) ** 2 / (n1 - 1) + (s2 ** 2 / n2) ** 2 / (n2 - 1))
    tcrit = sps.t.ppf(0.975, df_)
    diff = float(a.mean() - b.mean())

    size = "小" if abs(d) < 0.2 else "中" if abs(d) < 0.8 else "大"
    sig = "拒绝原假设（差异显著）" if p < 0.05 else "不能拒绝原假设（未见显著差异）"
    summary = (f"「{group_a}」均值 {a.mean():.2f}（n={n1}），「{group_b}」均值 {b.mean():.2f}（n={n2}）；"
               f"{_p_text(p)}，在 α=0.05 下{sig}；差值 {diff:.2f}，95% 置信区间 "
               f"[{diff - tcrit * se:.2f}, {diff + tcrit * se:.2f}]；"
               f"效应量 Cohen's d={d:.2f}（{size}）。")

    return {
        "kind": "ttest",
        "table": table,
        "test": "Welch t 检验",
        "statistic": round(float(stat), 4),
        "p_value": float(p),
        "df": round(float(df_), 2),
        "effect_size": round(d, 4),
        "effect_name": "Cohen's d",
        "diff": round(diff, 4),
        "ci": [round(diff - tcrit * se, 4), round(diff + tcrit * se, 4)],
        "groups": [
            {"name": str(group_a), "n": n1, "mean": round(float(a.mean()), 4),
             "std": round(float(s1), 4)},
            {"name": str(group_b), "n": n2, "mean": round(float(b.mean()), 4),
             "std": round(float(s2), 4)},
        ],
        "summary_cn": summary,
        "chart": {
            "type": "boxplot",
            "title": f"{value_col} 在不同 {group_col} 下的分布",
            "categories": [str(group_a), str(group_b)],
            "boxes": [_box(a), _box(b)],
        },
        "warnings": _warnings(n1 + n2, [n1, n2]),
    }


def _box(s: pd.Series) -> list[float]:
    return [round(float(s.min()), 3), round(float(s.quantile(0.25)), 3),
            round(float(s.median()), 3), round(float(s.quantile(0.75)), 3),
            round(float(s.max()), 3)]


def anova(ds: dict, table: str, value_col: str, group_col: str, max_groups: int = 10) -> dict:
    df = load_frame(ds, table, [value_col, group_col])
    values, groups = _group_series(df, value_col, group_col)
    counts = groups.value_counts()
    if len(counts) < 2:
        raise StatsError("分组列至少需要 2 个类别")
    keep = counts.head(max_groups).index
    samples = [values[groups == g] for g in keep]
    samples = [s for s in samples if len(s) >= 2]
    if len(samples) < 2:
        raise StatsError("可比较的分组不足 2 个")

    stat, p = sps.f_oneway(*samples)
    grand = values.mean()
    ss_between = sum(len(s) * (s.mean() - grand) ** 2 for s in samples)
    ss_total = ((values - grand) ** 2).sum()
    eta2 = float(ss_between / ss_total) if ss_total else 0.0
    sig = "拒绝原假设（组间存在显著差异）" if p < 0.05 else "不能拒绝原假设（组间差异不显著）"

    summary = (f"比较 {len(samples)} 组的 {value_col}：{_p_text(p)}，在 α=0.05 下{sig}；"
               f"η²={eta2:.3f}（{eta2 * 100:.1f}% 的变异可由分组解释）。"
               f"注意：方差分析只说明“有差异”，具体哪两组有差异需要事后多重比较。")

    return {
        "kind": "anova",
        "table": table,
        "test": "单因素方差分析",
        "statistic": round(float(stat), 4),
        "p_value": float(p),
        "effect_size": round(eta2, 4),
        "effect_name": "η²",
        "groups": [{"name": str(g), "n": int(len(s)), "mean": round(float(s.mean()), 4),
                    "std": round(float(s.std(ddof=1)), 4)} for g, s in zip(keep, samples)],
        "summary_cn": summary,
        "chart": {
            "type": "boxplot",
            "title": f"{value_col} 在不同 {group_col} 下的分布",
            "categories": [str(g) for g in keep],
            "boxes": [_box(s) for s in samples],
        },
        "warnings": _warnings(len(values), [len(s) for s in samples]),
    }


def chi2(ds: dict, table: str, row_col: str, col_col: str) -> dict:
    df = load_frame(ds, table, [row_col, col_col])
    ct = pd.crosstab(df[row_col].astype("string"), df[col_col].astype("string"))
    if ct.shape[0] < 2 or ct.shape[1] < 2:
        raise StatsError("列联表至少需要 2×2")
    stat, p, dof, expected = sps.chi2_contingency(ct, correction=False)
    n = int(ct.values.sum())
    v = float(math.sqrt(stat / (n * (min(ct.shape) - 1)))) if n else 0.0
    low_expected = int((expected < 5).sum())
    warn = _warnings(n)
    if low_expected:
        warn.append(f"有 {low_expected} 个单元格期望频数 < 5，卡方检验结果可能不可靠。")
    sig = "两变量不独立（存在关联）" if p < 0.05 else "未发现变量间关联"
    summary = (f"{row_col} 与 {col_col} 的列联表检验：χ²={stat:.2f}，df={dof}，{_p_text(p)}；"
               f"在 α=0.05 下{sig}；Cramér's V={v:.3f}（关联强度"
               f"{'弱' if v < 0.3 else '中等' if v < 0.5 else '强'}）。")
    return {
        "kind": "chi2",
        "table": table,
        "test": "卡方独立性检验",
        "statistic": round(float(stat), 4),
        "p_value": float(p),
        "dof": int(dof),
        "effect_size": round(v, 4),
        "effect_name": "Cramér's V",
        "table_2x2": {"index": [str(i) for i in ct.index],
                      "columns": [str(c) for c in ct.columns],
                      "values": ct.values.tolist()},
        "summary_cn": summary,
        "chart": {
            "type": "bar",
            "title": f"{row_col} × {col_col} 频数分布",
            "x_name": row_col,
            "y_name": "频数",
            "categories": [str(i) for i in ct.index],
            "series": [{"name": str(c), "data": ct[c].tolist()} for c in ct.columns],
        },
        "warnings": warn,
    }


# ---------------------------------------------------------------- 相关与回归
def correlation(ds: dict, table: str, x: str, y: str, method: str = "pearson") -> dict:
    df = load_frame(ds, table, [x, y]).dropna()
    if len(df) < 3:
        raise StatsError("有效样本不足")
    if method not in {"pearson", "spearman"}:
        raise StatsError("method 只支持 pearson / spearman")
    if method == "pearson":
        r, p = sps.pearsonr(df[x], df[y])
    else:
        r, p = sps.spearmanr(df[x], df[y])
    strength = "很弱" if abs(r) < 0.2 else "弱" if abs(r) < 0.4 else "中等" if abs(r) < 0.6 else "较强" if abs(r) < 0.8 else "强"
    summary = (f"{x} 与 {y} 的 {method} 相关系数 r={r:.3f}，{_p_text(p)}，n={len(df)}；"
               f"相关强度{strength}。相关不等于因果，可能存在混杂因素。")
    pts = df[[x, y]].head(500).round(4).values.tolist()
    return {
        "kind": "correlation",
        "table": table,
        "method": method,
        "r": round(float(r), 4),
        "p_value": float(p),
        "n": int(len(df)),
        "summary_cn": summary,
        "chart": {"type": "scatter", "title": f"{x} 与 {y} 的散点图",
                  "x_name": x, "y_name": y, "points": pts},
        "warnings": _warnings(len(df)),
    }


def regression(ds: dict, table: str, y: str, xs: list[str]) -> dict:
    import statsmodels.api as sm

    df = load_frame(ds, table, [y] + xs).dropna()
    if len(df) < len(xs) + 3:
        raise StatsError("样本量不足以做回归")
    X = sm.add_constant(df[xs].astype(float))
    model = sm.OLS(df[y].astype(float), X).fit()
    coefs = []
    for name in ["const"] + xs:
        coefs.append({
            "name": "常数项" if name == "const" else name,
            "coef": round(float(model.params[name]), 4),
            "std_err": round(float(model.bse[name]), 4),
            "p_value": float(model.pvalues[name]),
            "ci_low": round(float(model.conf_int().loc[name, 0]), 4),
            "ci_high": round(float(model.conf_int().loc[name, 1]), 4),
        })
    r2, adj = float(model.rsquared), float(model.rsquared_adj)
    summary = (f"{y} 对 {', '.join(xs)} 回归：R²={r2:.3f}（调整后 {adj:.3f}），n={len(df)}；"
               + "；".join(f"{c['name']} 系数 {c['coef']}（{_p_text(c['p_value'])}）" for c in coefs[1:])
               + "。R² 高不代表因果，也不代表预测一定准。")
    return {
        "kind": "regression",
        "table": table,
        "n": int(len(df)),
        "r2": round(r2, 4),
        "adj_r2": round(adj, 4),
        "coefs": coefs,
        "summary_cn": summary,
        "chart": _regression_band(model, df, xs, y),
        "warnings": _warnings(len(df)),
    }


def _regression_band(model, df, xs: list[str], y: str) -> dict | None:
    """单变量回归时给出拟合线 + 95% 预测区间，用于前端画置信带。"""
    if len(xs) != 1:
        return None
    import statsmodels.api as sm

    frame = model.get_prediction(sm.add_constant(df[xs].astype(float))).summary_frame(alpha=0.05)
    order = np.argsort(np.asarray(df[xs]).reshape(-1))
    # summary_frame 的列可能是 (n,1) 的二维结构，统一压成一维再排序
    x = np.asarray(df[xs]).reshape(-1)[order]
    fit = np.asarray(frame["mean"]).reshape(-1)[order]
    lower = np.asarray(frame["obs_ci_lower"]).reshape(-1)[order]
    upper = np.asarray(frame["obs_ci_upper"]).reshape(-1)[order]
    step = max(1, len(x) // 200)
    return {
        "type": "band",
        "title": f"{y} 对 {xs[0]} 的拟合与 95% 预测区间",
        "x_name": xs[0],
        "y_name": y,
        "x": [round(float(v), 4) for v in x[::step]],
        "y": [round(float(v), 4) for v in fit[::step]],
        "lower": [round(float(v), 4) for v in lower[::step]],
        "upper": [round(float(v), 4) for v in upper[::step]],
    }


# ---------------------------------------------------------------- 重抽样与模拟
def bootstrap(ds: dict, table: str, column: str, statistic: str = "mean",
              n_boot: int = 1000, confidence: float = 0.95, seed: int = 42) -> dict:
    df = load_frame(ds, table, [column])
    s = _numeric(df[column], column)
    n_boot = max(100, min(int(n_boot), 20000))
    rng = np.random.default_rng(seed)
    arr = s.to_numpy()
    stats_fn = {"mean": np.mean, "median": np.median, "std": np.std}[statistic] \
        if statistic in {"mean", "median", "std"} else None
    if stats_fn is None:
        raise StatsError("statistic 只支持 mean / median / std")
    idx = rng.integers(0, arr.size, size=(n_boot, arr.size))
    samples = stats_fn(arr[idx], axis=1)
    lo, hi = np.percentile(samples, [(1 - confidence) / 2 * 100, (1 + confidence) / 2 * 100])
    estimate = float(stats_fn(arr))
    summary = (f"{column} 的 {statistic} 估计为 {estimate:.2f}，"
               f"Bootstrap {n_boot} 次重抽样得到 {confidence:.0%} 置信区间 "
               f"[{lo:.2f}, {hi:.2f}]。区间宽度反映估计的不确定性，样本越少区间越宽。")
    hist, edges = np.histogram(samples, bins=30)
    return {
        "kind": "bootstrap",
        "table": table,
        "column": column,
        "statistic": statistic,
        "estimate": round(estimate, 4),
        "ci": [round(float(lo), 4), round(float(hi), 4)],
        "n_boot": n_boot,
        "summary_cn": summary,
        "chart": {"type": "histogram", "title": f"{statistic} 的重抽样分布",
                  "x_name": statistic, "y_name": "频数",
                  "categories": [f"{e:.2f}" for e in edges[:-1]],
                  "series": [{"name": "频数", "data": hist.tolist()}]},
        "warnings": _warnings(int(arr.size)),
    }


SIM_DISTS = {
    "normal": lambda rng, p, n: rng.normal(p.get("mu", 0.0), p.get("sigma", 1.0), n),
    "uniform": lambda rng, p, n: rng.uniform(p.get("low", 0.0), p.get("high", 1.0), n),
    "exponential": lambda rng, p, n: rng.exponential(p.get("scale", 1.0), n),
    "lognormal": lambda rng, p, n: rng.lognormal(p.get("mu", 0.0), p.get("sigma", 1.0), n),
}


def monte_carlo(distribution: str = "normal", params: dict | None = None,
                n_sims: int = 100_000, seed: int = 42, threshold: float | None = None) -> dict:
    if distribution not in SIM_DISTS:
        raise StatsError(f"distribution 只支持 {', '.join(SIM_DISTS)}")
    n_sims = max(1000, min(int(n_sims), 1_000_000))
    rng = np.random.default_rng(seed)
    values = SIM_DISTS[distribution](rng, params or {}, n_sims)
    p5, p50, p95 = np.percentile(values, [5, 50, 95])
    prob_above = float((values > threshold).mean()) if threshold is not None else None
    summary = (f"按 {distribution} 分布模拟 {n_sims:,} 次：均值 {values.mean():.2f}，"
               f"标准差 {values.std():.2f}，5%–95% 区间 [{p5:.2f}, {p95:.2f}]。")
    if prob_above is not None:
        summary += f" 超过阈值 {threshold} 的概率约 {prob_above:.2%}。"
    hist, edges = np.histogram(values, bins=40)
    return {
        "kind": "simulation",
        "distribution": distribution,
        "n_sims": n_sims,
        "mean": round(float(values.mean()), 4),
        "std": round(float(values.std()), 4),
        "p5": round(float(p5), 4),
        "p50": round(float(p50), 4),
        "p95": round(float(p95), 4),
        "threshold": threshold,
        "prob_above": round(prob_above, 6) if prob_above is not None else None,
        "summary_cn": summary,
        "chart": {"type": "histogram", "title": f"{distribution} 模拟分布",
                  "x_name": "取值", "y_name": "频数",
                  "categories": [f"{e:.2f}" for e in edges[:-1]],
                  "series": [{"name": "频数", "data": hist.tolist()}]},
        "warnings": [],
    }


def power_analysis(effect_size: float, alpha: float = 0.05, power: float = 0.8,
                   n_per_group: int | None = None) -> dict:
    from statsmodels.stats.power import TTestIndPower

    analysis = TTestIndPower()
    if n_per_group:
        achieved = float(analysis.power(effect_size=effect_size, nobs1=n_per_group,
                                        alpha=alpha, ratio=1.0))
        summary = (f"每组 n={n_per_group}、效应量 d={effect_size}、α={alpha} 时，"
                   f"统计功效为 {achieved:.2%}。低于 80% 意味着约 {1 - achieved:.0%} 的概率会漏掉真实差异。")
        return {"kind": "power", "n_per_group": n_per_group, "power": round(achieved, 4),
                "summary_cn": summary, "chart": None, "warnings": []}
    required = analysis.solve_power(effect_size=effect_size, alpha=alpha, power=power, ratio=1.0)
    required = int(math.ceil(required))
    summary = (f"要在 α={alpha} 下以 {power:.0%} 的功效检出效应量 d={effect_size}，"
               f"每组约需 {required} 个样本（两组共 {required * 2}）。")
    return {"kind": "power", "required_n_per_group": required, "power": power,
            "summary_cn": summary, "chart": None, "warnings": []}

# ---------------------------------------------------------------- QQ 图
def qq_plot(ds: dict, table: str, column: str) -> dict:
    """把标准化后的样本分位数与正态理论分位数对照，用于看分布是否接近正态。"""
    df = load_frame(ds, table, [column])
    s = _numeric(df[column], column).sort_values()
    n = int(s.size)
    if n < 8:
        raise StatsError("样本量太小（<8），QQ 图没有参考价值")

    z = (s - s.mean()) / s.std(ddof=1)
    probs = (np.arange(1, n + 1) - 0.5) / n
    theoretical = sps.norm.ppf(probs)
    step = max(1, n // 200)
    points = [[round(float(t), 4), round(float(v), 4)]
              for t, v in zip(theoretical[::step], z.to_numpy()[::step])]

    # 用首尾点估算参考线斜率，偏离越明显说明越不正态
    first, last = points[0], points[-1]
    slope = (last[1] - first[1]) / (last[0] - first[0]) if last[0] != first[0] else 1.0
    skew = float(s.skew()) if n > 2 else 0.0
    warn = []
    if abs(skew) > 1:
        warn.append(f"偏度 {skew:.2f}，分布明显偏斜，直接做 t 检验可能不稳，建议用非参数检验。")
    summary = (f"{column} 的 QQ 图（n={n}）：点越贴近参考线越接近正态；"
               f"当前偏度 {skew:.2f}、峰度 {float(s.kurtosis()) if n > 3 else 0.0:.2f}。")

    return {
        "kind": "qq",
        "table": table,
        "column": column,
        "n": n,
        "points": points,
        "reference": {"slope": round(slope, 4), "intercept": round(first[1] - slope * first[0], 4)},
        "summary_cn": summary,
        "chart": {"type": "qq", "title": f"{column} 的 QQ 图",
                  "x_name": "理论分位数", "y_name": "样本分位数", "points": points},
        "warnings": warn,
    }

def mann_whitney(ds: dict, table: str, value_col: str, group_col: str,
                 group_a: str, group_b: str) -> dict:
    """Mann-Whitney U：两组独立样本的非参数检验，不要求正态。"""
    df = load_frame(ds, table, [value_col, group_col])
    values, groups = _group_series(df, value_col, group_col)
    a = values[groups == str(group_a)]
    b = values[groups == str(group_b)]
    n1, n2 = len(a), len(b)
    if n1 < 3 or n2 < 3:
        raise StatsError(f"两组样本量不足（{n1} / {n2}），非参数检验建议每组 ≥3")

    stat, p = sps.mannwhitneyu(a, b, alternative="two-sided")
    # 秩二列相关：r = 1 - 2U/(n1*n2)，取值范围 [-1, 1]
    r = float(1 - 2 * stat / (n1 * n2))
    size = "小" if abs(r) < 0.1 else "中" if abs(r) < 0.3 else "大"
    sig = "拒绝原假设（分布差异显著）" if p < 0.05 else "不能拒绝原假设（未见显著差异）"
    summary = (f"「{group_a}」中位数 {a.median():.2f}（n={n1}），「{group_b}」中位数 {b.median():.2f}（n={n2}）；"
               f"Mann-Whitney U={stat:.1f}，{_p_text(p)}，在 α=0.05 下{sig}；"
               f"秩二列相关 r={r:.2f}（{size}）。该检验比较的是分布位置，不依赖正态假设。")

    return {
        "kind": "mann_whitney",
        "table": table,
        "test": "Mann-Whitney U 检验（非参数）",
        "statistic": round(float(stat), 4),
        "p_value": float(p),
        "effect_size": round(r, 4),
        "effect_name": "秩二列相关 r",
        "groups": [
            {"name": str(group_a), "n": n1, "median": round(float(a.median()), 4),
             "mean": round(float(a.mean()), 4)},
            {"name": str(group_b), "n": n2, "median": round(float(b.median()), 4),
             "mean": round(float(b.mean()), 4)},
        ],
        "summary_cn": summary,
        "chart": {
            "type": "boxplot",
            "title": f"{value_col} 在「{group_a}」与「{group_b}」的分布",
            "categories": [str(group_a), str(group_b)],
            "boxes": [_box(a), _box(b)],
        },
        "warnings": _warnings(n1 + n2, [n1, n2]),
    }


def wilcoxon(ds: dict, table: str, col_a: str, col_b: str) -> dict:
    """Wilcoxon 符号秩：两列配对样本的非参数检验（例：前后测）。"""
    df = load_frame(ds, table, [col_a, col_b])
    a = pd.to_numeric(df[col_a], errors="coerce")
    b = pd.to_numeric(df[col_b], errors="coerce")
    mask = a.notna() & b.notna()
    a, b = a[mask], b[mask]
    n = len(a)
    if n < 5:
        raise StatsError(f"配对样本量不足（{n}），Wilcoxon 建议 ≥5 对")
    diff = a - b
    if (diff == 0).all():
        raise StatsError("两列完全相同，无法检验")

    stat, p = sps.wilcoxon(a, b, zero_method="wilcox", alternative="two-sided")
    # 效应量 r = Z / sqrt(N)，用正态近似换算
    z = sps.norm.isf(p / 2)
    r = float(z / math.sqrt(n))
    size = "小" if abs(r) < 0.1 else "中" if abs(r) < 0.3 else "大"
    sig = "拒绝原假设（前后差异显著）" if p < 0.05 else "不能拒绝原假设（未见显著差异）"
    summary = (f"配对样本 n={n}；「{col_a}」中位数 {a.median():.2f}，"
               f"「{col_b}」中位数 {b.median():.2f}，差值中位数 {diff.median():.2f}；"
               f"Wilcoxon 统计量={stat:.1f}，{_p_text(p)}，在 α=0.05 下{sig}；"
               f"效应量 r={r:.2f}（{size}）。")

    return {
        "kind": "wilcoxon",
        "table": table,
        "test": "Wilcoxon 符号秩检验（非参数配对）",
        "statistic": round(float(stat), 4),
        "p_value": float(p),
        "effect_size": round(r, 4),
        "effect_name": "效应量 r",
        "n_pairs": n,
        "median_diff": round(float(diff.median()), 4),
        "summary_cn": summary,
        "chart": {
            "type": "boxplot",
            "title": f"{col_a} 与 {col_b} 的配对差异",
            "categories": [col_a, col_b],
            "boxes": [_box(a), _box(b)],
        },
        "warnings": _warnings(n),
    }