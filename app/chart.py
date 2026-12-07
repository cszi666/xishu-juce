# -*- coding: utf-8 -*-
"""图表推荐：不调用模型，按结果集形状决定，省一次调用也更容易解释。"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

NUMERIC_TYPES = (int, float, Decimal)


def _is_number(v) -> bool:
    return isinstance(v, NUMERIC_TYPES) and not isinstance(v, bool)


def _is_date_like(values: list) -> bool:
    for v in values[:5]:
        if isinstance(v, (dt.date, dt.datetime)):
            return True
    for v in values[:5]:
        if isinstance(v, str) and len(v) >= 7 and v[4] in "-/" and v[:4].isdigit():
            return True
    return False


def recommend(columns: list[str], rows: list[list], question: str = "") -> dict | None:
    if not rows or not columns:
        return None

    numeric_cols = []
    for idx, _ in enumerate(columns):
        sample = [r[idx] for r in rows if idx < len(r) and r[idx] is not None][:10]
        if sample and all(_is_number(v) for v in sample):
            numeric_cols.append(idx)
    if not numeric_cols:
        return None

    cat_cols = [i for i in range(len(columns)) if i not in numeric_cols]
    y = [columns[i] for i in numeric_cols[-1:]]
    y_all = [columns[i] for i in numeric_cols]
    title = (question or "查询结果")[:26]

    # 单值指标卡
    if len(columns) == 1 and len(rows) <= 3:
        return {"type": "bar", "x": columns[0], "y": y, "title": title}

    if cat_cols:
        x_idx = cat_cols[0]
        x_values = [r[x_idx] for r in rows]
        n = len(rows)
        if _is_date_like(x_values) and n > 2:
            return {"type": "line", "x": columns[x_idx], "y": y, "title": title}
        if n <= 6 and len(numeric_cols) == 1 and _looks_like_share(rows, numeric_cols[0]):
            return {"type": "pie", "x": columns[x_idx], "y": y, "title": title}
        return {"type": "bar", "x": columns[x_idx], "y": y_all[:2], "title": title}

    # 全是数值：把第一列当类目轴画折线
    if len(columns) >= 2:
        return {"type": "line", "x": columns[0], "y": y_all[1:2], "title": title}
    return {"type": "bar", "x": columns[0], "y": y, "title": title}


def _looks_like_share(rows: list[list], idx: int) -> bool:
    values = [r[idx] for r in rows if isinstance(r[idx], NUMERIC_TYPES)]
    if not values:
        return False
    total = sum(float(v) for v in values)
    if total <= 0:
        return False
    return abs(total - 100) < 1.5 or abs(total - 1) < 0.01
