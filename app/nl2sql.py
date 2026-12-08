# -*- coding: utf-8 -*-
"""NL2SQL 编排：检索 → 生成 → 护栏 → 执行 → 纠错（≤ N 次）→ 结论。

这一层是整个作品的核心，也是答辩时要逐行讲清楚的部分。
它刻意保持“可读的直线逻辑”，不使用黑盒 Agent：
每一步都写入 trace，前端与评测共用同一条链路。
"""
from __future__ import annotations

import re
import time
from typing import Callable

from app import store
from app.chart import detect_preference, recommend
from app.config import get_settings
from app.duck import QueryError, QueryTimeout, execute
from app.guard import validate
from app.llm import LLMError, estimate_cost, get_llm
from app.verify import verify

Emit = Callable[[dict], None]

OVERVIEW_PATTERNS = (
    "代表什么", "是什么意思", "是什么数据", "数据概况", "数据说明",
    "有哪些字段", "字段含义", "能分析什么", "可以分析什么", "介绍一下",
    "代表了什么", "代表啥", "表示什么", "表示的什么",
    "说明了什么", "表明了什么", "说明什么", "表明什么", "什么意思",
)


def is_overview_question(question: str) -> bool:
    """判断是不是"这份数据是什么"这类元问题（不该走 NL2SQL）。"""
    q = question.strip()
    if any(p in q for p in OVERVIEW_PATTERNS):
        return True
    short_meta = ("这些数据", "这份数据", "这个数据", "这表", "这张表", "这个表格")
    data_words = ("多少", "统计", "合计", "平均", "最大", "最小", "趋势", "排名", "占比", "每个", "各")
    if len(q) <= 18 and any(p in q for p in short_meta):
        # "这张表里华东有多少" 是查数，不是问数据含义
        return not any(w in q for w in data_words)
    # "……是什么 / 干啥的 / 做什么的" + 提到表或数据
    tail = q.rstrip("？?。！! ")
    if len(q) <= 16 and tail.endswith(("是什么", "是啥", "干啥的", "干什么的", "做什么的", "什么意思")):
        if any(k in q for k in ("表", "数据", "字段", "列")):
            return True
    return False


VAGUE_PATTERNS = ("做个数据分析", "分析一下", "分析数据", "看看数据", "帮我分析",
                  "有什么发现", "看看", "分析下", "随便看看")


def is_vague_question(question: str) -> bool:
    """问题太笼统时先追问，而不是硬生成一条 SQL。"""
    q = question.strip()
    return len(q) <= 14 and any(p in q for p in VAGUE_PATTERNS)


def _suggestions(ds: dict) -> list[str]:
    """根据当前表结构给出 3 个可点的候选问题。"""
    tables = ds["profile"].get("tables", [])
    if not tables:
        return []
    cols = tables[0].get("columns", [])

    def is_id(name: str) -> bool:
        low = name.lower()
        return any(k in low for k in ("编号", "序号", "id", "代码", "单号"))

    numeric = [c["name"] for c in cols
               if any(h in c["type"].upper() for h in ("INT", "DOUBLE", "DECIMAL", "REAL", "NUMERIC"))
               and not is_id(c["name"])]
    dates = [c["name"] for c in cols if any(h in c["type"].upper() for h in ("DATE", "TIME"))]
    cats = [c for c in cols if c["name"] not in numeric and c["name"] not in dates
            and not is_id(c["name"]) and (c.get("distinct") or 99) <= 50]

    out = [f"一共有多少行数据（表 {tables[0]['name']}）？"]
    if cats and numeric:
        out.append(f"按「{cats[0]['name']}」统计「{numeric[0]}」的合计")
    elif cats:
        out.append(f"按「{cats[0]['name']}」统计行数")
    if dates and numeric:
        out.append(f"「{dates[0]}」按月看「{numeric[0]}」的趋势")
    elif numeric:
        out.append(f"「{numeric[0]}」的平均值是多少")
    elif dates:
        out.append(f"「{dates[0]}」最近 30 天的记录有多少条")
    return out[:3]


def _dataset_summary(ds: dict, max_cols: int = 12) -> str:
    lines = []
    for table in ds["profile"].get("tables", []):
        cols = table.get("columns", [])[:max_cols]
        lines.append(f'表 {table["name"]}（{table["rows"]} 行，{len(table.get("columns", []))} 列）')
        for col in cols:
            bits = [f'  - {col["name"]} {col["type"]}']
            if col.get("distinct") is not None:
                bits.append(f'基数 {col["distinct"]}')
            if col.get("null_ratio"):
                bits.append(f'空值率 {col["null_ratio"]:.0%}')
            if col.get("samples"):
                bits.append("样例：" + "、".join(str(s) for s in col["samples"][:3]))
            lines.append("，".join(bits))
    return "\n".join(lines)


class PipelineError(Exception):
    pass


def select_tables(profile: dict, question: str) -> list[dict]:
    """检索：表少时全给，表多时按问题里的关键词打分。"""
    s = get_settings()
    tables = profile.get("tables", [])
    if len(tables) <= s.max_tables_in_prompt:
        return tables

    q = question.lower()

    def score(table: dict) -> int:
        hits = 0
        if table["name"].lower() in q:
            hits += 5
        for col in table["columns"]:
            if col["name"].lower() in q:
                hits += 3
            samples = col.get("samples") or []
            if any(str(v) and str(v).lower() in q for v in samples):
                hits += 2
        return hits

    ranked = sorted(tables, key=score, reverse=True)
    picked = [t for t in ranked if score(t) > 0][: s.max_tables_in_prompt]
    return picked or ranked[: s.max_tables_in_prompt]


def _run_impl(ds: dict, question: str, emit: Emit | None = None) -> dict:
    emit = emit or (lambda _evt: None)
    s = get_settings()
    started = time.perf_counter()
    steps: list[dict] = []
    tokens = {"prompt": 0, "completion": 0}
    attempts = 0

    def record(stage: str, message: str, data: dict | None = None, duration_ms: int = 0) -> None:
        steps.append({"stage": stage, "message": message, "duration_ms": duration_ms})
        emit({"event": "stage", "stage": stage, "message": message, "data": data or {}})

    # --- 1. 检索 ---------------------------------------------------------
    t = time.perf_counter()
    catalog = select_tables(ds["profile"], question)
    if not catalog:
        raise PipelineError("当前数据源没有可用的表")
    n_cols = sum(len(tb["columns"]) for tb in catalog)
    record("retrieve", f"命中 {len(catalog)} 张表 / {n_cols} 个字段",
           {"tables": [tb["name"] for tb in catalog]},
           int((time.perf_counter() - t) * 1000))

    allowed = [tb["name"] for tb in catalog]
    llm = get_llm()

    # --- 数据概览模式：问"这些数据代表什么"时不生成 SQL，直接解释结构 ---
    if is_overview_question(question):
        record("profile", "识别为数据概览问题，跳过 SQL 生成")
        summary = _dataset_summary(ds)
        table = catalog[0]["name"]
        try:
            preview = execute(ds["db_path"], f'SELECT * FROM "{table}"')
            columns = preview["columns"]
            rows = preview["rows"][:8]
        except (QueryError, QueryTimeout):
            columns, rows = [], []

        t2 = time.perf_counter()
        try:
            text = llm.describe_dataset(question, summary).text
        except LLMError:
            text = ""
        if not text:
            text = "这是一份结构化数据：\n" + summary
        record("explain", "已生成数据说明", {}, int((time.perf_counter() - t2) * 1000))

        latency_ms = int((time.perf_counter() - started) * 1000)
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds["id"], question, "", "overview",
                         latency_ms, tokens, 0.0, steps)
        return {
            "trace_id": trace_id,
            "datasource_id": ds["id"],
            "question": question,
            "status": "overview",
            "sql": "",
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": False,
            "chart": None,
            "explanation": text + f"\n\n（以上为前 {len(rows)} 行预览，共 {catalog[0]['rows']} 行）",
            "latency_ms": latency_ms,
            "tokens": tokens,
            "cost_usd": 0.0,
            "attempts": 0,
            "verification": {"level": "ok", "findings": [],
                             "summary_cn": "数据概览模式：未执行 SQL，不存在答错风险"},
            "steps": steps,
        }

    # --- 模糊问题：先追问，不硬生成 SQL ---
    if is_vague_question(question):
        record("clarify", "问题过于笼统，先追问")
        suggestions = _suggestions(ds)
        latency_ms = int((time.perf_counter() - started) * 1000)
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds["id"], question, "", "clarify",
                         latency_ms, tokens, 0.0, steps)
        hint = "；".join(suggestions) if suggestions else "可以先问「一共有多少行数据」"
        return {
            "trace_id": trace_id,
            "datasource_id": ds["id"],
            "question": question,
            "status": "clarify",
            "sql": "",
            "columns": [],
            "rows": [],
            "row_count": 0,
            "truncated": False,
            "chart": None,
            "explanation": f"这个问题有点笼统，我不确定你想看哪方面的分析。可以试试：{hint}",
            "suggestions": suggestions,
            "latency_ms": latency_ms,
            "tokens": tokens,
            "cost_usd": 0.0,
            "attempts": 0,
            "verification": {"level": "ok", "findings": [],
                             "summary_cn": "澄清模式：未执行 SQL"},
            "steps": steps,
        }

    # --- 2..N 生成 + 校验 + 执行，失败则带着错误重试 --------------------
    sql: str | None = None
    result: dict | None = None
    error_note: str | None = None
    previous_sql: str | None = None
    last_error: str | None = None

    for attempt in range(1, s.max_repair_attempts + 2):
        attempts = attempt
        t = time.perf_counter()
        try:
            generated = llm.generate_sql(question, catalog, error_note, previous_sql)
        except LLMError as exc:
            record("error", f"模型调用失败：{exc}")
            raise PipelineError(str(exc)) from exc
        gen_ms = int((time.perf_counter() - t) * 1000)
        tokens["prompt"] += generated.prompt_tokens
        tokens["completion"] += generated.completion_tokens

        # 模型主动声明"这个问题用现有字段答不了"——如实拒绝，不进入重试
        raw = generated.text.strip()

        # 模型认为问题太笼统 → 转澄清，不硬答
        if raw.upper().startswith("__CLARIFY__"):
            ask = raw.split(":", 1)[1].strip() if ":" in raw else ""
            suggestions = _suggestions(ds)
            latency_ms = int((time.perf_counter() - started) * 1000)
            record("clarify", "模型判断问题过于笼统，转为追问")
            trace_id = store.new_id("tr")
            store.save_trace(trace_id, ds["id"], question, "", "clarify",
                             latency_ms, tokens,
                             estimate_cost(tokens["prompt"], tokens["completion"]), steps)
            hint = "；".join(suggestions) if suggestions else "请补充想看的口径或维度"
            return {
                "trace_id": trace_id,
                "datasource_id": ds["id"],
                "question": question,
                "status": "clarify",
                "sql": "",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "chart": None,
                "explanation": (f"{ask or '你想看哪方面的分析？'} 可以试试：{hint}"),
                "suggestions": suggestions,
                "latency_ms": latency_ms,
                "tokens": tokens,
                "cost_usd": round(estimate_cost(tokens["prompt"], tokens["completion"]), 6),
                "attempts": attempt,
                "verification": {"level": "ok", "findings": [],
                                 "summary_cn": "澄清模式：未执行 SQL"},
                "steps": steps,
            }

        if raw.upper().startswith("__UNSUPPORTED__"):
            missing = raw.split(":", 1)[1].strip() if ":" in raw else ""
            latency_ms = int((time.perf_counter() - started) * 1000)
            record("clarify", f"缺少字段「{missing}」，已拒绝作答" if missing else "现有字段无法回答该问题")
            trace_id = store.new_id("tr")
            store.save_trace(trace_id, ds["id"], question, None, "unsupported",
                             latency_ms, tokens,
                             estimate_cost(tokens["prompt"], tokens["completion"]), steps)
            detail = f"「{missing}」" if missing else "所问的维度或指标"
            return {
                "trace_id": trace_id,
                "datasource_id": ds["id"],
                "question": question,
                "status": "unsupported",
                "sql": None,
                "columns": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "chart": None,
                "explanation": f"当前数据源里找不到{detail}对应的字段，无法可靠回答。"
                               f"可以换一种问法，或先上传包含该字段的数据。",
                "latency_ms": latency_ms,
                "tokens": tokens,
                "cost_usd": round(estimate_cost(tokens["prompt"], tokens["completion"]), 6),
                "attempts": attempt,
                "steps": steps,
            }

        check = validate(generated.text, allowed)
        if not check["ok"]:
            last_error = check["reason"]
            record("retry", f"第 {attempt} 次生成被护栏拦截：{check['reason']}",
                   {"attempt": attempt, "sql": generated.text[:400]}, gen_ms)
            error_note, previous_sql = check["reason"], generated.text
            continue

        candidate = check["sql"]
        record("generate", "已生成 SQL", {"sql": candidate, "attempt": attempt}, gen_ms)

        t = time.perf_counter()
        record("validate", "只读校验通过", {"ok": True},
               int((time.perf_counter() - t) * 1000))

        t = time.perf_counter()
        try:
            result = execute(ds["db_path"], candidate)
        except (QueryError, QueryTimeout) as exc:
            last_error = str(exc)
            record("retry", f"执行失败，准备第 {attempt} 次纠错：{str(exc)[:120]}",
                   {"attempt": attempt}, int((time.perf_counter() - t) * 1000))
            error_note, previous_sql = str(exc), candidate
            continue

        sql = candidate
        record("execute", f"执行完成 {result['row_count']} 行",
               {"rows": result["row_count"], "duration_ms": result["duration_ms"]},
               int((time.perf_counter() - t) * 1000))
        break

    if result is None or sql is None:
        latency = int((time.perf_counter() - started) * 1000)
        store.save_trace(store.new_id("tr"), ds["id"], question, previous_sql, "failed",
                         latency, tokens, estimate_cost(tokens["prompt"], tokens["completion"]), steps)
        raise PipelineError(f"连续 {attempts} 次未能得到可执行结果：{last_error or '未知错误'}")

    # --- 结果自检（验证层）----------------------------------------------
    verdict = verify(ds, sql, result, question)
    record("verify", f"结果自检：{verdict['summary_cn']}",
           {"level": verdict["level"], "findings": verdict["findings"]})
    answer_status = "suspect" if verdict["level"] == "block" else "ok"

    # --- 结论 ------------------------------------------------------------
    t = time.perf_counter()
    try:
        _pref = detect_preference(question)
        _hint = {"map": "中国地图", "pie": "饼图", "bar": "柱状图", "line": "折线图"}.get(_pref or "", "")
        explanation = llm.explain(question, result["columns"], result["rows"], chart_hint=_hint).text
    except Exception:  # 结论失败不影响主流程
        explanation = ""
    tokens["prompt"] += 0
    record("explain", "已生成结论", {}, int((time.perf_counter() - t) * 1000))

    if verdict["level"] != "ok":
        explanation = (explanation + "`n`n⚠ " + verdict["summary_cn"]).strip()

    chart = recommend(result["columns"], result["rows"], question,
                       preferred=detect_preference(question))
    record("chart", f"推荐图表：{chart['type'] if chart else '表格'}", {"chart": chart})

    latency_ms = int((time.perf_counter() - started) * 1000)
    cost = estimate_cost(tokens["prompt"], tokens["completion"])
    trace_id = store.new_id("tr")
    store.save_trace(trace_id, ds["id"], question, sql, answer_status, latency_ms, tokens, cost, steps)

    return {
        "trace_id": trace_id,
        "datasource_id": ds["id"],
        "question": question,
        "sql": sql,
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": result["row_count"],
        "truncated": result["truncated"],
        "chart": chart,
        "explanation": explanation,
        "latency_ms": latency_ms,
        "tokens": tokens,
        "cost_usd": round(cost, 6),
        "attempts": attempts,
        "status": answer_status,
        "verification": verdict,
        "steps": steps,
    }

# ---------------------------------------------------------------- 会话上下文
# 每个数据源记住最近几轮问答，用来理解"那总金额呢""都行"这类追问。
_HISTORY: dict[str, list[dict]] = {}
_PENDING: dict[str, list[str]] = {}
_HISTORY_MAX = 3
_ACCEPT_WORDS = {"都行", "随便", "都可以", "你决定", "看你的", "都行吧", "行", "好"}


def _is_followup(question: str) -> bool:
    """短句 + 指代/追加词，才当作追问去改写，避免把正常问题改坏。"""
    q = question.strip()
    if len(q) > 24:
        return False
    return any(m in q for m in ("那", "这个", "这表", "改成", "换成", "加上", "再来", "呢", "都行", "可以吗", "能否", "原来表", "刚才"))


def _rewrite(history: list[dict], question: str) -> str | None:
    try:
        text = get_llm().rewrite_question(history[-3:], question).text.strip()
    except Exception:  # noqa: BLE001
        return None
    if not text or len(text) > 120:
        return None
    return text


def run_pipeline(ds: dict, question: str, emit: Emit | None = None) -> dict:
    """入口：澄清的后续答复、追问改写、历史记录都在这一层处理。"""
    emit = emit or (lambda _evt: None)
    ds_id = ds["id"]
    q = question.strip()

    # 想改数据：只读系统，直接说明
    if is_write_request(q):
        trace_id = store.new_id("tr")
        msg = ("这是个只读分析系统，不会改动你的数据。"
               "如果需要换一份数据，请重新上传文件（同名文件会作为新数据源）。"
               "要分析现有数据可以问：各区域金额、按月的趋势、某个字段的分布。")
        store.save_trace(trace_id, ds_id, question, "", "unsupported", 0,
                         {"prompt": 0, "completion": 0}, 0.0,
                         [{"stage": "guard", "message": "识别为写操作请求，只读系统拒绝", "duration_ms": 0}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "unsupported", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None, "explanation": msg,
            "suggestions": _suggestions(ds), "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "只读系统：未执行任何写操作"},
            "steps": [{"stage": "guard", "message": "写操作请求", "duration_ms": 0}],
            "effective_question": question,
        }

    # 统计面板转过来的结果：让模型用通俗语言解释，不跑 SQL
    if is_stats_explain(q):
        summary = q[len(STATS_MARK):].strip()
        t0 = time.perf_counter()
        result = None
        try:
            result = get_llm().explain_stats(summary)
            text = (result.text or "").strip()
        except Exception:  # noqa: BLE001
            text = summary
        if not text:
            text = summary
        latency_ms = int((time.perf_counter() - t0) * 1000)
        tok = {"prompt": getattr(result, "prompt_tokens", 0) or 0,
               "completion": getattr(result, "completion_tokens", 0) or 0}
        cost = estimate_cost(tok["prompt"], tok["completion"])
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds_id, question, "", "explain", latency_ms, tok, cost,
                         [{"stage": "explain", "message": "解释统计结果", "duration_ms": latency_ms}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "explain", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None, "explanation": text,
            "suggestions": _suggestions(ds), "latency_ms": latency_ms,
            "tokens": tok, "cost_usd": round(cost, 6), "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "统计解释：未执行 SQL"},
            "steps": [{"stage": "explain", "message": "统计结果解释", "duration_ms": 0}],
            "effective_question": question,
        }

    # 问坐标轴含义：用最近一次图表的结构解释
    if is_axis_question(q):
        spec = _LAST_CHART.get(ds_id)
        trace_id = store.new_id("tr")
        if spec:
            y = "、".join(spec.get("y") or [])
            kind = {"bar": "柱状图", "line": "折线图", "pie": "饼图"}.get(spec.get("type"), "图表")
            text = (f"最近这张{kind}：横轴（X）是「{spec.get('x')}」，表示分类/时间；"
                    f"纵轴（Y）是「{y}」，表示统计出来的数值。"
                    f"比如「{spec.get('x')}」里的每一类，对应纵轴上一个数值。")
        else:
            text = "还没有生成过图表。可以先问一个分组问题（例如「各区域的金额」），出图后我再解释每个轴代表什么。"
        store.save_trace(trace_id, ds_id, question, "", "clarify", 0,
                         {"prompt": 0, "completion": 0}, 0.0,
                         [{"stage": "clarify", "message": "解释坐标轴含义", "duration_ms": 0}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "clarify", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None, "explanation": text,
            "suggestions": _suggestions(ds), "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "澄清模式：未执行 SQL"},
            "steps": [{"stage": "clarify", "message": "解释坐标轴", "duration_ms": 0}],
            "effective_question": question,
        }

    # 只是应答（OK/好的）：礼貌确认并引导
    if is_acknowledgement(q):
        suggestions = _suggestions(ds)
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds_id, question, "", "clarify", 0,
                         {"prompt": 0, "completion": 0}, 0.0,
                         [{"stage": "clarify", "message": "用户应答，未执行分析", "duration_ms": 0}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "clarify", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None,
            "explanation": "收到。接下来想看哪方面的分析？" + ("比如：" + "；".join(suggestions) if suggestions else ""),
            "suggestions": suggestions, "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "应答：未执行 SQL"},
            "steps": [{"stage": "clarify", "message": "用户应答", "duration_ms": 0}],
            "effective_question": question,
        }

    # 预测类问题：说明边界 + 给可做的事
    if is_forecast_question(q):
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds_id, question, "", "clarify", 0,
                         {"prompt": 0, "completion": 0}, 0.0,
                         [{"stage": "clarify", "message": "预测类问题，转为说明边界", "duration_ms": 0}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "clarify", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None, "explanation": FORECAST_TIP,
            "suggestions": _suggestions(ds), "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "澄清模式：未执行 SQL"},
            "steps": [{"stage": "clarify", "message": "预测类问题", "duration_ms": 0}],
            "effective_question": question,
        }

    # 跨数据源对比：说明边界，给出可行做法
    if is_cross_dataset(q):
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds_id, question, "", "unsupported", 0,
                         {"prompt": 0, "completion": 0}, 0.0,
                         [{"stage": "guard", "message": "跨数据源对比请求，超出单源分析范围", "duration_ms": 0}])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "unsupported", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None, "explanation": CROSS_TIP,
            "suggestions": _suggestions(ds), "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "单数据源分析：未执行 SQL"},
            "steps": [{"stage": "guard", "message": "跨数据源对比", "duration_ms": 0}],
            "effective_question": question,
        }

    # 乱码/纯符号输入：直接说没看懂，别浪费一次模型调用
    if _is_gibberish(q):
        suggestions = _suggestions(ds)
        hint = "；".join(suggestions) if suggestions else "例如：一共有多少行数据？"
        latency_ms = 0
        trace_id = store.new_id("tr")
        store.save_trace(trace_id, ds_id, question, "", "clarify", latency_ms,
                         {"prompt": 0, "completion": 0}, 0.0, [
                             {"stage": "clarify", "message": "输入无法识别，提示重新描述", "duration_ms": 0}
                         ])
        return {
            "trace_id": trace_id, "datasource_id": ds_id, "question": question,
            "status": "clarify", "sql": "", "columns": [], "rows": [], "row_count": 0,
            "truncated": False, "chart": None,
            "explanation": f"没看懂这句话，能换个说法吗？比如：{hint}",
            "suggestions": suggestions, "latency_ms": latency_ms,
            "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0, "attempts": 0,
            "verification": {"level": "ok", "findings": [], "summary_cn": "澄清模式：未执行 SQL"},
            "steps": [{"stage": "clarify", "message": "输入无法识别", "duration_ms": 0}],
            "effective_question": question,
        }

    # 上一轮是澄清，用户回"都行" —— 直接采用第一个建议
    pending = _PENDING.get(ds_id) or []
    if pending and q in _ACCEPT_WORDS:
        q = pending[0]
        emit({"event": "stage", "stage": "clarify", "message": f"按建议继续：{q}", "data": {}})

    history = _HISTORY.get(ds_id) or []
    standalone = q

    # "那用柱状图呢"这类：沿用上一轮的问题，只换图表类型
    chart_ask = next((w for w in ("柱状图", "柱形图", "条形图", "折线图", "饼图", "散点图", "地图",
                                  "图像", "图表", "可视化", "画出来") if w in q), None)
    if not chart_ask and any(k in q for k in ("图来表示", "图来展示", "图展示", "画个图",
                                              "用图", "图表表示", "用图形")):
        chart_ask = "合适的图表"
    refers_prev = any(k in q for k in ("原来表", "原来的表", "这张表", "该表", "上面的", "刚才", "上一张"))
    if history and chart_ask and (q.startswith(("那", "这", "把", "将", "改成", "换成", "用", "能否", "可以"))
                                  or len(q) <= 12 or refers_prev):
        concrete = ("柱状图", "柱形图", "条形图", "折线图", "饼图", "散点图")
        suffix = chart_ask if chart_ask in concrete else "合适的图表"
        standalone = f"{history[-1]['question']}，用{suffix}展示"
        emit({"event": "stage", "stage": "rewrite",
              "message": f"沿用上一轮口径：{standalone}", "data": {}})
    elif history and _is_followup(q) and not is_overview_question(q):
        rewritten = _rewrite(history, q)
        if rewritten and rewritten != q:
            standalone = rewritten
            emit({"event": "stage", "stage": "rewrite", "message": f"结合上文改写：{standalone}", "data": {}})

    answer = _run_impl(ds, standalone, emit)

    # 改写反而让模型答不了：退回用户原话再试一次，别把能答的问题弄丢
    if answer.get("status") == "unsupported" and standalone != q:
        emit({"event": "stage", "stage": "rewrite", "message": "改写结果无法回答，退回原问题", "data": {}})
        answer = _run_impl(ds, q, emit)
        standalone = q
    answer["question"] = question          # 回显用户原话
    answer["effective_question"] = standalone
    answer["status"] = answer.get("status") or "ok"

    if answer.get("chart"):
        _LAST_CHART[ds_id] = answer["chart"]

    if answer["status"] in {"ok", "suspect"}:
        _HISTORY[ds_id] = (history + [{
            "question": standalone,
            "sql": answer.get("sql") or "",
            "columns": answer.get("columns") or [],
        }])[-_HISTORY_MAX:]
        _PENDING.pop(ds_id, None)
    elif answer["status"] == "clarify":
        _PENDING[ds_id] = list(answer.get("suggestions") or [])

    return answer


def reset_context(ds_id: str | None = None) -> None:
    """测试或切换数据源时清空上下文。"""
    if ds_id is None:
        _HISTORY.clear()
        _PENDING.clear()
        _LAST_CHART.clear()
    else:
        _HISTORY.pop(ds_id, None)
        _PENDING.pop(ds_id, None)
        _LAST_CHART.pop(ds_id, None)

def _is_gibberish(text: str) -> bool:
    """没有汉字也没有字母数字（例如 "????????"）就当作无效输入。"""
    if not text:
        return True
    meaningful = sum(1 for ch in text if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    if meaningful == 0:
        return True
    return len(text) >= 3 and meaningful / len(text) < 0.3

WRITE_PATTERNS = (
    "更改表", "修改表", "改表", "修改数据", "更改数据", "变更数据", "删除数据", "删除行",
    "更新数据", "插入数据", "新增数据", "添加数据", "写入数据", "改一下数据", "清空表",
)


def is_write_request(question: str) -> bool:
    """用户想改数据：系统是只读分析，要明确告诉他不支持，而不是含糊地说答不了。"""
    q = question.strip()
    return any(p in q for p in WRITE_PATTERNS)

def is_cross_dataset(question: str) -> bool:
    """问“这个数据和另一个文件有什么区别”——一次只分析一个数据源。"""
    q = question.strip()
    if ".csv" in q.lower() or ".parquet" in q.lower():
        return any(k in q for k in ("区别", "对比", "差异", "和", "与", "比"))
    if any(k in q for k in ("另一个数据源", "其他数据源", "另一张表", "不同的数据源")):
        return True
    # "和 t8 的区别"：提到另一个像文件名的标识（含数字或下划线）
    return bool(re.search(r"[和与]\s*[A-Za-z][\w.\-]{0,30}\s*的?\s*(区别|差异|对比)", q))


CROSS_TIP = ("我一次只能分析一个数据源，没法直接比较两个上传文件。"
             "有两种做法：① 分别上传后在左侧切换，各自看结论；"
             "② 把两张表合成一个 CSV（加一列「来源」标明出处）再上传，就能按来源分组对比。")

FORECAST_PATTERNS = (
    "接下来", "未来", "会往哪", "会走向", "预测", "走势会", "下一步会", "以后会",
)


def is_forecast_question(question: str) -> bool:
    """问"接下来会怎样"：不能预测未来，要说明能做什么（历史趋势/外推）。"""
    q = question.strip()
    return any(p in q for p in FORECAST_PATTERNS)


FORECAST_TIP = ("我不预测未来——只能说清楚历史数据长什么样。"
                "可以做两类事：① 看历史趋势（按月/按天聚合）；"
                "② 在「统计分析」里用线性回归做简单外推（会给拟合区间，不是预言）。")

ACK_WORDS = {"ok", "okay", "好", "好的", "好滴", "收到", "可以", "行", "嗯", "没问题", "继续", "明白了"}


def is_acknowledgement(question: str) -> bool:
    """用户只是在确认/应答（如 OK），不需要跑分析。"""
    q = question.strip().strip("!。.!~ ").lower()
    return q in ACK_WORDS

_LAST_CHART: dict[str, dict] = {}

AXIS_WORDS = ("横坐标", "纵坐标", "横轴", "纵轴", "坐标轴", "x 轴", "y 轴", "x轴", "y轴")


def is_axis_question(question: str) -> bool:
    q = question.strip().lower()
    return any(w.lower() in q for w in AXIS_WORDS)

STATS_MARK = "【统计分析】"


def is_stats_explain(question: str) -> bool:
    """统计面板"转入对话"的消息以固定前缀开头。"""
    return question.strip().startswith(STATS_MARK)