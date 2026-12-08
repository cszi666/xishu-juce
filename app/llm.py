# -*- coding: utf-8 -*-
"""LLM 提供方：live 走 OpenAI 兼容接口，mock 走本地规则（离线答辩兜底）。

抽象只有两个方法，是为了让“换模型”不影响编排层：
    generate_sql(question, catalog, error_note, previous_sql) -> LLMResult
    explain(question, columns, rows) -> LLMResult
以后接 Vanna / LangChain 时，也只是换一个 BaseLLM 的实现。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

import httpx

from app.config import get_settings


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class LLMError(Exception):
    pass


class BaseLLM:
    name = "base"

    def generate_sql(self, question: str, catalog: list[dict], error_note: str | None = None,
                     previous_sql: str | None = None) -> LLMResult:
        raise NotImplementedError

    def explain(self, question: str, columns: list[str], rows: list[list],
                chart_hint: str = "") -> LLMResult:
        raise NotImplementedError

    def describe_dataset(self, question: str, summary: str) -> LLMResult:
        """解释"这份数据是什么"——不生成 SQL。"""
        raise NotImplementedError

    def rewrite_question(self, history: list[dict], question: str) -> LLMResult:
        """把追问（"那总金额呢""都行"）改写成能独立回答的问句。"""
        raise NotImplementedError

    def explain_stats(self, summary: str) -> LLMResult:
        """用通俗中文解释一条统计分析结果。"""
        raise NotImplementedError


# ---------------------------------------------------------------- live
def _catalog_text(catalog: list[dict]) -> str:
    lines = []
    for table in catalog:
        lines.append(f'表 {table["name"]}（约 {table["rows"]} 行）')
        for col in table["columns"]:
            bits = [f'  - "{col["name"]}" {col["type"]}']
            if col.get("distinct") is not None:
                bits.append(f'基数 {col["distinct"]}')
            if col.get("samples"):
                sample = "、".join(col["samples"][:5])
                bits.append(f'样例：{sample}')
            lines.append("，".join(bits))
    return "\n".join(lines)


SYSTEM_PROMPT = """你是一个严谨的数据分析助手，把中文问题翻译成 DuckDB SQL。

规则：
1. 只输出一条 SELECT 查询，不要输出解释、不要用 markdown 代码块。
2. 只能使用给定的表和字段，字段名必须与给定完全一致，不要臆造字段。
3. 中文标识符用双引号包裹，例如 AS "订单数"。
4. 明细类查询请加 LIMIT 200；聚合结果按数值倒序并 LIMIT 50。
5. 时间范围不明确时，不要擅自加时间过滤。
6. 需要计算比率时用 CAST(... AS DOUBLE) 避免整数除法。
7. 注释一律不写。
8. 如果问题所问的维度或指标在给定字段里根本不存在，只输出一行 __UNSUPPORTED__，
   绝对不要改用别的字段硬凑答案。
9. 用户说"近 30 天 / 最近一周 / 本月 / 上个月"这类相对时间时，用
   `>= current_date - INTERVAL 30 DAY` 之类的写法，不要编造具体日期。
10. 用户说"横坐标是 A、纵坐标是 B"时：A 当分组字段、B 当度量字段，生成聚合查询；
    如果 A 或 B 不是真实列名，挑最接近的列并在结果里说明改用了哪个。
11. 字段分散在多张表时用 JOIN：先找同名或同含义的键列（如 客户号 / 订单号 / id），
    写 `FROM 表A AS a JOIN 表B AS b ON a.键 = b.键`；只 SELECT 需要的列，
    聚合前注意关联是否会让行数翻倍（一对多时先聚合再关联）。"""

FEW_SHOT = """示例：
表 orders（约 1200 行）
  - "region" VARCHAR，基数 5，样例：华东、华南
  - "amount" DOUBLE
  - "created_at" TIMESTAMP
问题：各区域的销售额是多少？
SQL：SELECT "region" AS "区域", SUM("amount") AS "销售额" FROM orders GROUP BY 1 ORDER BY 2 DESC LIMIT 50"""


class OpenAICompatibleLLM(BaseLLM):
    name = "live"

    def __init__(self) -> None:
        self.s = get_settings()

    def _chat(self, system: str, user: str) -> LLMResult:
        s = self.s
        if not s.llm_api_key:
            raise LLMError("未配置 SQLENS_LLM_API_KEY，无法调用在线模型")
        payload = {
            "model": s.llm_model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": s.llm_temperature,
        }
        try:
            with httpx.Client(timeout=s.llm_timeout_s) as client:
                resp = client.post(
                    f"{s.llm_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {s.llm_api_key}"},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMError(f"调用模型失败：{exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"模型返回 {resp.status_code}：{resp.text[:200]}")
        data = resp.json()
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
        usage = data.get("usage") or {}
        return LLMResult(
            text=text.strip(),
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
        )

    def generate_sql(self, question: str, catalog: list[dict], error_note: str | None = None,
                     previous_sql: str | None = None) -> LLMResult:
        from datetime import date

        parts = [f"今天是 {date.today().isoformat()}。",
                 _catalog_text(catalog), "", FEW_SHOT, "", f"问题：{question}"]
        if previous_sql:
            parts += ["", "上一次生成的 SQL 执行失败：", previous_sql,
                      f"错误信息：{error_note or '未知错误'}", "请修正后重新生成，只输出 SQL。"]
        return self._chat(SYSTEM_PROMPT, "\n".join(parts))

    def describe_dataset(self, question: str, summary: str) -> LLMResult:
        system = ("你是数据分析师。用户想了解这份数据的含义。"
                  "请用 3–5 句中文说明：数据大致是什么业务场景、有哪些关键字段、可以做什么分析。"
                  "只依据给出的字段信息，不要编造字段或数值。")
        user = f"{summary}\\n\\n用户问题：{question}"
        return self._chat(system, user)

    def rewrite_question(self, history: list[dict], question: str) -> LLMResult:
        """把追问改写成可独立回答的问句（保留上一轮口径）。"""
        system = ("把用户的最新追问改写成一句完整、可独立回答的数据分析问题。"
                  "保留上一轮的口径与字段，只补全省略的部分。"
                  "只输出改写后的问句本身，不要解释、不要加引号。")
        ctx = "\n".join(f"上一轮问：{h.get('question', '')}" for h in history[-3:])
        return self._chat(system, f"{ctx}\n\n最新追问：{question}")

    def explain_stats(self, summary: str) -> LLMResult:
        system = ("你是统计顾问。用户刚做完一次统计分析，把结论交给你。"
                  "请用 3–5 句通俗中文说明：这次检验在比什么、结果说明什么、"
                  "效应量算大还是小、能不能下结论、还应注意什么（样本量/前提假设）。"
                  "不要重复公式，不要编造 summary 里没有的数字。")
        return self._chat(system, f"统计结果：{summary}")

    def explain(self, question: str, columns: list[str], rows: list[list],
                chart_hint: str = "") -> LLMResult:
        sample = json.dumps(rows[:10], ensure_ascii=False)
        user = (f"问题：{question}\n列名：{columns}\n前若干行结果：{sample}\n"
                "请用一句中文（不超过 60 字）概括这个结果说明了什么，不要输出 SQL。")
        return self._chat("你是数据分析师，用一句话给出结论，不要输出 SQL。", user)


# ---------------------------------------------------------------- mock
NUMERIC_HINTS = ("INT", "DOUBLE", "FLOAT", "DECIMAL", "REAL", "HUGEINT", "BIGINT", "NUMERIC")
DATE_HINTS = ("DATE", "TIMESTAMP", "TIME")

# 中文语义 → 字段名片段：让离线规则也能听懂“销售额”“人数”这类说法
NUMERIC_SEMANTIC = [
    (("销售额", "金额", "营收", "收入", "单价", "价格"), ("金额", "amount", "price", "revenue", "sales")),
    (("数量", "件数", "销量"), ("数量", "quantity", "qty")),
    (("成绩", "分数", "得分"), ("成绩", "score", "grade")),
    (("学分",), ("学分", "credit")),
]
CATEGORY_SEMANTIC = [
    (("区域", "地区", "省份", "城市"), ("区域", "地区", "region", "province", "city")),
    (("渠道", "来源"), ("渠道", "channel", "source")),
    (("品类", "类别", "分类"), ("品类", "类别", "category")),
    (("课程", "科目"), ("课程", "course", "subject")),
    (("年级",), ("年级", "grade", "year")),
]
DATE_SEMANTIC = (("日期", "时间", "每天", "每月", "按月", "月份"), ("日期", "时间", "date", "time", "month"))
COUNT_WORDS = ("多少条", "多少笔", "多少门", "多少单", "订单数", "订单量", "记录数",
               "人数", "条数", "次数", "笔数", "几个")

# 模型判断“这个问题用给定字段回答不了”时的约定输出
UNSUPPORTED = "__UNSUPPORTED__"

# 这些词太泛，不能当“维度”去校验（否则“按月份”之类会被误判）
GENERIC_DIM_WORDS = ("数量", "金额", "时间", "月份", "月", "年", "季度", "周", "天", "日期",
                     "种类", "类型", "客户", "订单", "记录", "数据", "情况", "趋势", "分布")


def unknown_dimension(question: str, columns: list[dict]) -> str | None:
    """找出“按/各 X 的…”里的 X，若 schema 里根本没有这个维度，返回 X。

    只处理带明确终止词的句式（各 X 的 / 按 X 统计 / 不同 X 的），
    宁可漏判也不要误判——误判会把能答的问题拒掉。
    """
    m = re.search(r"(?:各|按|不同|每个|分别)\s*([\u4e00-\u9fa5A-Za-z]{1,6}?)"
                  r"(?=的|统计|分布|来|是|有|多少)", question)
    if not m:
        return None
    word = m.group(1)
    # 单字泛称（年/月/天）只做完全相等判断，否则“年级”会被“年”误伤
    if any((w == word) or (len(w) >= 2 and (w in word or word in w)) for w in GENERIC_DIM_WORDS):
        return None
    # 只认“真实存在的列名与样例值”。语义词典只用于把中文翻成列名，
    # 不能拿它证明字段存在——否则“年级”会因为词典里有这个词而被误判为可答。
    haystack = " ".join([c["name"] for c in columns])
    haystack += " " + " ".join(str(s) for c in columns for s in (c.get("samples") or []))
    return None if word in haystack else word


class MockLLM(BaseLLM):
    """离线规则引擎：足够跑通演示与测试，也能在断网答辩时顶上。

    它不是“假装聪明”，而是明确标注为离线模拟，前端会显示橙色状态点。
    """

    name = "mock"

    def __init__(self) -> None:
        self._calls = 0

    def generate_sql(self, question: str, catalog: list[dict], error_note: str | None = None,
                     previous_sql: str | None = None) -> LLMResult:
        self._calls += 1
        sql = self._build(question, catalog, self._calls)
        tokens = max(8, len(question) // 2 + 40)
        return LLMResult(text=sql, prompt_tokens=tokens, completion_tokens=max(8, len(sql) // 3))

    # -- 选字段 -----------------------------------------------------------
    @staticmethod
    def _pick(pool: list[dict], semantic: list[tuple], q: str) -> dict | None:
        if not pool:
            return None
        by_name = [c for c in pool if c["name"].lower() in q.lower()]
        if by_name:
            return by_name[0]
        for keywords, fragments in semantic:
            if any(k in q for k in keywords):
                for col in pool:
                    if any(f in col["name"].lower() for f in fragments):
                        return col
        return None

    def _build(self, question: str, catalog: list[dict], call_no: int) -> str:
        if not catalog:
            return "SELECT 1 AS ok"
        table = catalog[0]
        tname = table["name"]
        cols = table["columns"]
        qt = f'"{tname}"'
        q = question

        # 演示“自纠错”：第一轮故意用一个不存在的字段，触发执行报错后重试
        if "重试演示" in q and call_no == 1:
            return f'SELECT "no_such_column" FROM {qt} LIMIT 10'

        # 问的维度压根不在 schema 里：如实拒绝，而不是拿最近的列硬凑
        missing = unknown_dimension(q, cols)
        if missing:
            return f"{UNSUPPORTED}:{missing}"

        numeric = [c for c in cols if any(h in c["type"].upper() for h in NUMERIC_HINTS)]
        dates = [c for c in cols if any(h in c["type"].upper() for h in DATE_HINTS)]
        cats = [c for c in cols if c not in numeric and c not in dates]

        target_date = self._pick(dates, [DATE_SEMANTIC], q) or (dates[0] if dates else None)
        target_num = self._pick(numeric, NUMERIC_SEMANTIC, q) or (numeric[0] if numeric else None)
        target_cat = self._pick(cats, CATEGORY_SEMANTIC, q) or (cats[0] if cats else None)
        wants_count = any(w in q for w in COUNT_WORDS)

        limit_match = re.search(r"(前|top)\s*(\d+)", q, re.I)
        top_n = max(int(limit_match.group(2)) if limit_match else 10, 5)

        def agg(force_sum: bool = False, grouped: bool = False) -> str:
            if wants_count and not force_sum:
                return "COUNT(*)"
            if target_num is None:
                return "COUNT(*)"
            col = f'CAST("{target_num["name"]}" AS DOUBLE)'
            if any(k in q for k in ("平均", "均值")):
                return f"ROUND(AVG({col}), 2)"
            # 分组/排名语境里的“最高”是在排座次，聚合仍应是求和
            if not grouped and any(k in q for k in ("最大", "最高")):
                return f"ROUND(MAX({col}), 2)"
            if not grouped and any(k in q for k in ("最小", "最低")):
                return f"ROUND(MIN({col}), 2)"
            return f"ROUND(SUM({col}), 2)"

        alias = "记录数" if agg() == "COUNT(*)" else "合计"

        # 相对时间：近 N 天 / 最近 N 天
        m_rel = re.search(r"(?:近|最近|过去)\s*(\d+)\s*天", q)
        if m_rel and target_date:
            n = int(m_rel.group(1))
            return (f'SELECT CAST("{target_date["name"]}" AS DATE) AS "日期", {agg()} AS "{alias}" '
                    f'FROM {qt} WHERE CAST("{target_date["name"]}" AS DATE) >= current_date - INTERVAL {n} DAY '
                    f"GROUP BY 1 ORDER BY 1")

        # 趋势
        if any(k in q for k in ("趋势", "变化", "走势", "每月", "按月")) and target_date:
            return (f"SELECT date_trunc('month', CAST(\"{target_date['name']}\" AS TIMESTAMP)) AS \"月份\", "
                    f"{agg(grouped=True)} AS \"{alias}\" FROM {qt} GROUP BY 1 ORDER BY 1 LIMIT 60")

        # 分组
        if target_cat and any(k in q for k in ("各", "按", "每个", "分别", "不同", "分布")):
            return (f'SELECT "{target_cat["name"]}" AS "类别", {agg(grouped=True)} AS "{alias}" FROM {qt} '
                    f"GROUP BY 1 ORDER BY 2 DESC LIMIT 50")

        # 排名
        if any(k in q for k in ("最高", "最大", "最多", "top", "前几", "排名")):
            key = target_cat or target_num
            if key is not None:
                return (f'SELECT "{key["name"]}" AS "名称", {agg(grouped=True)} AS "{alias}" FROM {qt} '
                        f"GROUP BY 1 ORDER BY 2 DESC LIMIT {top_n}")

        # 单值聚合
        if wants_count or any(k in q for k in ("多少", "几")):
            if agg() == "COUNT(*)":
                return f'SELECT COUNT(*) AS "记录数" FROM {qt}'
        if target_num and any(k in q for k in ("平均", "均值")):
            return f'SELECT {agg(True)} AS "平均值" FROM {qt}'
        if target_num and any(k in q for k in ("总和", "合计", "总额", "求和")):
            return f'SELECT {agg(True)} AS "合计" FROM {qt}'

        # 兜底：优先给“分类 + 合计”，比 SELECT * 更像分析
        if target_cat and numeric:
            num = target_num or numeric[0]
            return (f'SELECT "{target_cat["name"]}" AS "类别", '
                    f'ROUND(SUM(CAST("{num["name"]}" AS DOUBLE)), 2) AS "合计" '
                    f"FROM {qt} GROUP BY 1 ORDER BY 2 DESC LIMIT 30")
        return f"SELECT * FROM {qt} LIMIT 20"

    # -- 统计结果解释（离线模式只做转述）-----------------------------------
    def explain_stats(self, summary: str) -> LLMResult:
        text = ("这是刚才那次统计分析的结果：" + summary
                + "\n（离线模拟模式下只做转述；接真实模型后会补充「这个结论能说明什么、不能说明什么」。）")
        return LLMResult(text=text, prompt_tokens=20, completion_tokens=len(text) // 2)

    # -- 追问改写（离线模式不猜，原样返回）---------------------------------
    def rewrite_question(self, history: list[dict], question: str) -> LLMResult:
        return LLMResult(text=question, prompt_tokens=0, completion_tokens=0)

    # -- 数据概览 ---------------------------------------------------------
    def describe_dataset(self, question: str, summary: str) -> LLMResult:
        text = _template_describe(summary)
        return LLMResult(text=text, prompt_tokens=30, completion_tokens=len(text) // 2)

    # -- 结论 -------------------------------------------------------------
    def explain(self, question: str, columns: list[str], rows: list[list],
                chart_hint: str = "") -> LLMResult:
        text = _template_explain(columns, rows)
        return LLMResult(text=text, prompt_tokens=20, completion_tokens=len(text) // 2)


def _template_describe(summary: str) -> str:
    """离线模式下的数据说明：直接复述结构，不编造业务含义。"""
    return (
        "这是一份结构化数据，摘要如下：\n"
        + summary
        + "\n可以尝试这样问：一共有多少行？按某个字段分组统计？某个数值字段的平均值或趋势？"
    )


def _template_explain(columns: list[str], rows: list[list]) -> str:
    if not rows:
        return "查询没有返回数据，可能是筛选条件过严，或该口径下确实没有记录。"
    if len(rows) == 1 and columns:
        cell = rows[0][0]
        if isinstance(cell, (int, float)):
            return f"统计结果为 {_fmt(cell)}。"
        return "查询返回 1 行结果。"
    numeric_idx = [i for i, _ in enumerate(columns)
                   if any(isinstance(r[i], (int, float)) for r in rows[:5])]
    if numeric_idx and len(rows) > 1:
        idx = numeric_idx[-1]
        best = max(rows, key=lambda r: (r[idx] if isinstance(r[idx], (int, float)) else float("-inf")))
        name = best[0] if len(columns) > 1 else "该项"
        return f"共 {len(rows)} 组，{name} 最高，为 {_fmt(best[idx])}，可进一步按时间或维度拆解。"
    return f"查询返回 {len(rows)} 行结果。"


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def get_llm() -> BaseLLM:
    s = get_settings()
    if s.llm_mode.lower() == "live" and s.llm_api_key:
        return OpenAICompatibleLLM()
    return MockLLM()


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    s = get_settings()
    if s.llm_mode.lower() != "live":
        return 0.0
    return (prompt_tokens * s.price_in_usd_per_mtok +
            completion_tokens * s.price_out_usd_per_mtok) / 1_000_000
