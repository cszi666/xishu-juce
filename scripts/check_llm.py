# -*- coding: utf-8 -*-
"""LLM 连通性自检：验证 key / base_url / 模型名，并顺手量一次真实生成的耗时与花费。

    python scripts/check_llm.py
    python scripts/check_llm.py --question "各渠道的订单数量"

它会：
1. 打印当前配置（key 只显示前 6 位）；
2. 用一段固定的表结构生成一条 SQL；
3. 用 guard 校验该 SQL 是否只读、是否命中白名单；
4. 报告耗时、token 用量与按配置单价估算的费用。

不需要上传数据，也不需要启动服务。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.guard import validate  # noqa: E402
from app.llm import LLMError, estimate_cost, get_llm  # noqa: E402

DEMO_CATALOG = [{
    "name": "sales",
    "rows": 5000,
    "columns": [
        {"name": "订单号", "type": "VARCHAR", "distinct": 5000, "samples": ["SO000001"]},
        {"name": "下单日期", "type": "DATE", "distinct": 541, "samples": ["2025-01-03"]},
        {"name": "区域", "type": "VARCHAR", "distinct": 5, "samples": ["华东", "华南", "华北"]},
        {"name": "渠道", "type": "VARCHAR", "distinct": 5, "samples": ["线上直营", "线下门店"]},
        {"name": "品类", "type": "VARCHAR", "distinct": 5, "samples": ["家用电器", "数码配件"]},
        {"name": "数量", "type": "BIGINT", "distinct": 5, "samples": ["1", "2"]},
        {"name": "金额", "type": "DOUBLE", "distinct": 4933, "samples": ["199.0"]},
    ],
}]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", default="各区域的销售金额是多少，按从高到低排")
    args = parser.parse_args()

    s = get_settings()
    mode = "live" if (s.llm_mode.lower() == "live" and s.llm_api_key) else "mock"
    print("=" * 60)
    print(f"模式      : {mode}")
    print(f"base_url  : {s.llm_base_url}")
    print(f"model     : {s.llm_model}")
    print(f"api_key   : {(s.llm_api_key[:6] + '…') if s.llm_api_key else '（未配置，将使用离线规则引擎）'}")
    print("=" * 60)

    llm = get_llm()
    started = time.perf_counter()
    try:
        result = llm.generate_sql(args.question, DEMO_CATALOG)
    except LLMError as exc:
        print(f"调用失败：{exc}")
        return 1
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    print(f"\n问题：{args.question}")
    print(f"SQL ：{result.text.strip()}")
    print(f"耗时：{elapsed_ms} ms")
    print(f"token：输入 {result.prompt_tokens} / 输出 {result.completion_tokens}")

    check = validate(result.text, ["sales"])
    print(f"护栏：{'通过' if check['ok'] else '拦截 —— ' + str(check['reason'])}")

    cost = estimate_cost(result.prompt_tokens, result.completion_tokens)
    print(f"费用：${cost:.6f}（约 {cost * 7.1:.4f} 元）")
    if mode == "mock":
        print("\n当前是离线规则引擎，以上数字不是真实模型消耗。")
        print("要接真实模型，请把 .env 里的 SQLENS_LLM_MODE 改成 live 并填 key。")
    return 0 if check["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
