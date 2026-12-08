# -*- coding: utf-8 -*-
"""验证层：对"已经跑出一个结果"的回答做二次核对。

为什么需要它：护栏只能保证 SQL 安全，保证不了 SQL 正确。
实测中系统会把"占比"答成"合计"、把"只统计线上"答成全渠道，
这些错误如果不拦，用户会当成真的。

这里的检查全部是**可解释的规则**，不需要再调一次模型：
- 意图检查：问题要占比/筛选/去重/趋势，SQL 里却没有对应结构；
- 字段覆盖：问题提到的字段没出现在 SQL 里；
- 值覆盖：问题提到的具体取值（如"华东"）没有出现在 WHERE 里；
- 形态检查：空结果、聚合却没有 GROUP BY、JOIN 可能造成行数膨胀。
"""
from __future__ import annotations

import re

import sqlglot
from sqlglot import exp

RATIO_WORDS = ("占比", "比例", "比率", "百分比", "占多少", "占几成")
FILTER_WORDS = ("只统计", "只看", "仅统计", "仅看", "其中", "排除", "除了", "限定在")
DISTINCT_WORDS = ("不同", "去重", "唯一", "多少个不同", "几种", "多少种")
TREND_WORDS = ("趋势", "变化", "走势", "每月", "按月", "逐月", "月度")

_NUMERIC_SAMPLE = re.compile(r"^-?\d+(\.\d+)?$")


def _flag(code: str, level: str, message: str, evidence: str = "") -> dict:
    return {"code": code, "level": level, "message": message, "evidence": evidence}


def _columns_of(profile: dict) -> tuple[list[str], list[str]]:
    names, samples = [], []
    for table in profile.get("tables", []):
        for col in table.get("columns", []):
            names.append(col["name"])
            for s in (col.get("samples") or [])[:5]:
                text = str(s)
                if text and not _NUMERIC_SAMPLE.match(text) and len(text) >= 2:
                    samples.append(text)
    return names, samples


# 计数型问句里，"数量/金额/编号"这类词往往只是口语，不是要引用该字段
_COUNT_Q = ("多少条", "多少笔", "多少门", "多少个", "数量", "个数", "条数", "笔数", "几个", "几家")
_MEASURE_LIKE = ("数量", "金额", "单价", "价格", "时间", "日期")


def _missing_field(names: list[str], question: str, sql_l: str) -> str | None:
    """找出"问题里点了名、但 SQL 没用上"的字段。

    两条降噪规则，都是实测踩出来的：
    - 计数问句（多少/几/个数）里出现"数量/金额/编号"时，通常不是要这个字段；
    - 长列名取前两个字做族名（客户编号 → 客户），这样"每个客户"能被识别为引用客户编号。
    """
    for name in names:
        if len(name) < 2:
            continue
        hit = name in question
        # 长列名取前两个字做族名时，必须是"每个X / 各X / 按X"这种分组口吻才算引用：
        # "每个客户的客单价" → 引用客户编号；"单笔订单的最低金额" → 订单只是普通名词。
        if not hit and len(name) >= 4:
            head = name[:2]
            if any(f"{p}{head}" in question for p in ("每个", "各", "按")):
                hit = True
        if not hit or name.lower() in sql_l:
            continue
        is_count_q = any(w in question for w in _COUNT_Q)
        is_measure = name in _MEASURE_LIKE or name.endswith(("号", "编号", "ID", "id"))
        if is_count_q and is_measure:
            continue
        return name
    return None


def verify(ds: dict, sql: str, result: dict, question: str) -> dict:
    """返回 {level, findings, summary_cn}；level ∈ ok / warn / block。"""
    try:
        ast = sqlglot.parse_one(sql, read="duckdb")
    except Exception:  # noqa: BLE001 - 解析不了就不做结构检查
        ast = None

    has_where = has_group = has_join = has_distinct = has_div = has_time = has_agg = False
    if ast is not None:
        has_where = ast.find(exp.Where) is not None
        has_group = ast.find(exp.Group) is not None
        has_join = ast.find(exp.Join) is not None
        has_distinct = ast.find(exp.Distinct) is not None
        has_div = ast.find(exp.Div) is not None
        has_agg = any(isinstance(node, exp.AggFunc) for node in ast.walk())
        time_nodes = tuple(
            cls for cls in (getattr(exp, "TimestampTrunc", None), getattr(exp, "DateTrunc", None),
                            getattr(exp, "StrToTime", None), getattr(exp, "DateTrunc", None))
            if cls is not None
        )
        has_time = any(isinstance(node, time_nodes) for node in ast.walk()) if time_nodes else False

    sql_l = sql.lower()
    findings: list[dict] = []

    # ---- 1. 意图 vs SQL 结构 ----
    if any(w in question for w in RATIO_WORDS) and not has_div:
        findings.append(_flag("INTENT_RATIO", "warn",
                              "问题问的是占比/比率，但 SQL 里没有除法——很可能只给了合计。", sql[:120]))
    if any(w in question for w in FILTER_WORDS) and not has_where:
        findings.append(_flag("INTENT_FILTER", "warn",
                              "问题里有限定条件（只统计/其中/排除），但 SQL 没有 WHERE。", sql[:120]))
    if any(w in question for w in DISTINCT_WORDS) and not has_distinct:
        findings.append(_flag("INTENT_DISTINCT", "warn",
                              "问题要的是去重计数，但 SQL 没有 DISTINCT。", sql[:120]))
    if any(w in question for w in TREND_WORDS) and not has_time:
        findings.append(_flag("INTENT_TREND", "warn",
                              "问题要的是时间趋势，但 SQL 没有按时间粒度聚合。", sql[:120]))

    # ---- 2. 问题提到的字段是否真的用上了 ----
    names, samples = _columns_of(ds.get("profile", {}))
    missing = _missing_field(names, question, sql_l)
    if missing:
        findings.append(_flag("FIELD_MISSING", "block",
                              f"问题提到「{missing}」，但生成的 SQL 完全没有用到这个字段。",
                              sql[:120]))

    # ---- 3. 问题提到的具体取值是否进入了过滤条件 ----
    for value in samples:
        if value in question and value.lower() not in sql_l:
            findings.append(_flag("VALUE_MISSING", "warn",
                                  f"问题提到「{value}」，但 SQL 没有对应的过滤条件。", sql[:120]))
            break

    # ---- 4. 结果形态 ----
    row_count = int(result.get("row_count") or 0)
    if row_count == 0:
        findings.append(_flag("EMPTY_RESULT", "warn",
                              "查询返回 0 行，可能是条件过严或该口径下确实无数据。"))
    if has_agg and not has_group and row_count > 1:
        findings.append(_flag("NO_GROUP_BY", "warn",
                              f"SQL 用了聚合但没有 GROUP BY，却返回 {row_count} 行，可能漏了分组。"))
    if has_join:
        findings.append(_flag("JOIN_FANOUT", "info",
                              "SQL 含 JOIN，关联键可能造成行数膨胀，建议核对总数。"))

    levels = {f["level"] for f in findings}
    level = "block" if "block" in levels else "warn" if "warn" in levels else "ok"
    if not findings:
        summary = "自检通过：SQL 结构与问题意图一致。"
    else:
        key = "需要人工确认" if level == "block" else "存在风险点"
        summary = f"{key}：" + "；".join(f["message"] for f in findings if f["level"] != "info")
    return {"level": level, "findings": findings, "summary_cn": summary}
