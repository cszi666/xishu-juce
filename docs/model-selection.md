# LLM 选型（2026-12 调研）

> **使用提醒**：本页的价格与型号来自 2026 年 12 月抓取的公开页面，各家改价/改名很频繁。
> 接入前请以官方定价页为准；代码侧只依赖「OpenAI 兼容的 `/chat/completions`」，
> 换型号只改 `.env` 里两个字段，不动一行代码。

## 一、结论（先看这里）

| 档位 | 选择 | 月费（按 200 问/天） | 适用场景 | 主要风险 |
|---|---|---|---|---|
| 零成本 | 本地 Ollama + Arctic-Text2SQL-R1-7B | 电费 | 断网答辩兜底 | CPU 上 6–8 tok/s，一条 SQL 等 20–40 秒；复杂 JOIN 与中文列名仍会错 |
| **主力（推荐）** | 通义 `qwen-plus`/`qwen-flash` 或智谱 `glm-4-flash` | ≈ 10–30 元 | 日常开发与答辩主演示 | 低价档在多表 JOIN 上明显弱于旗舰 |
| 效果优先 | DeepSeek `deepseek-flash`（闲时约半价） | ≈ 15–30 元 | 论文里的“主模型” | 高峰时段限流，需要重试与退避；`deepseek-chat` 已于 2026-07 停用 |

**给本项目的默认选择**：先跑 `mock`（零依赖），拿到 key 后切 **DeepSeek `deepseek-flash`**（国内直连、OpenAI 兼容、
成本低、工具调用稳定），答辩前再用 Ollama 录一条离线演示作为兜底。这与“无 API 就用 DeepSeek 模型”的要求一致。

## 二、云 API 对比（节选，价格为输入/输出 每百万 token）

| 模型 | OpenAI 兼容 | 价格 USD/M | 国内直连 | 备注 |
|---|---|---|---|---|
| DeepSeek（chat 档） | 是 | 约 0.28 / 1.13（闲时约半价） | 是 | 1M 上下文，JSON/工具调用稳定 |
| 通义 Qwen（flash 档） | 是（DashScope 兼容模式） | 约 0.11 / 0.38 | 是 | 最便宜的靠谱档，适合高频调试 |
| 智谱 GLM（flash 档） | 是 | 约 0.11 / 0.39 | 是 | 有免费额度 |
| Kimi（pro 档） | 是 | 约 2.00 / 10.00 | 是 | 长文本强，贵；注意旧型号已宣布退役 |
| 豆包（pro 档） | 是（方舟） | 约 0.85 / 4.23 | 是 | 上下文偏小，schema 长时要裁剪 |
| OpenAI / Claude / Gemini | 是 / 兼容层 | 0.10–10.00 | 否，需代理 | 只适合做对照实验，不能作为答辩主链路 |

## 三、本地轻量模型（i7-13620H / 16 GB / 纯 CPU，Q4 量化）

| 模型 | 参数 | 量化后内存 | CPU 速度 | NL2SQL 适用性 |
|---|---|---|---|---|
| Qwen3.5-4B | 4B | 3.5–4.5 GB | 12–18 tok/s | 一般，靠 few-shot 硬撑 |
| Qwen3.5-9B | 9B | 8–9 GB | 5–8 tok/s | 较好，但吃内存 |
| Gemma 4 E4B | 7.5B/4B 有效 | ~3.2 GB | 8–12 tok/s | 一般 |
| Phi-4-mini | 3.8B | ~3 GB | 15–25 tok/s | 一般 |
| **Arctic-Text2SQL-R1-7B** | 7B | ~4.7 GB | 6–8 tok/s | **7B 档最好**（BIRD dev 68.9） |
| OmniSQL-7B | 7B | ~4.7 GB | 6–8 tok/s | 好（BIRD dev 63.17） |
| DuckDB-NSQL-7B | 7B | ~4.5 GB | 6–8 tok/s | DuckDB 方言友好，无公开 BIRD 分 |
| SQLCoder2-15B | 15B | ~9.5 GB | 3–4 tok/s | 好但吃满内存，不建议笔记本 |

**本机现实**：16 GB 内存、空闲约 5 GB、C/D 盘各剩约 10 GB。跑 7B Q4 需要 4.7 GB 内存 + 4–5 GB 磁盘，
**能跑但会和 DuckDB、浏览器、IDE 抢内存**；9B 及以上基本不用考虑。

## 四、三个必须知道的坑

1. **中文标识符**：DuckDB 要求双引号，模型爱输出反引号或不加引号，`SELECT 销售额` 必报错。
   所以生成后必须过一遍解析 + 表/列白名单（本项目 `app/guard.py` 就是干这个的）。
2. **schema 塞不下就会“猜表名”**：表一多，整库 DDL 塞进上下文既贵又降低准确率，
   必须做“表 → 列”两级检索（P1 计划里的 RAG），而不是全量硬塞。
3. **计费不是线性的**：DeepSeek 有高峰/闲时双价，部分厂商超过 32K 上下文后单价上浮。
   论文里写成本时，必须注明取样时间与上下文长度，否则数字对不上。

## 五、怎么切（三步）

```ini
# .env
SQLENS_LLM_MODE=live
SQLENS_LLM_BASE_URL=https://api.deepseek.com/v1
SQLENS_LLM_API_KEY=sk-xxxx
SQLENS_LLM_MODEL=deepseek-flash
```

```powershell
# 先用自检脚本确认 key、连通性、SQL 生成都正常（会打印耗时与花费）
.\.venv\Scripts\python scripts\check_llm.py
```

自检通过后重启服务，页面左上角的状态点会从「离线模拟」变成「在线模型」。

## 六、托管 NL2SQL 服务（不推荐）

Vanna 开源版 MIT 可直接用，托管版约 50 美元/月起且每天只有 20 次问答；
Dataherald 已于 2024 年停更、公司关闭；AI2SQL 之类的通用 SQL 助手不接你的 DuckDB。
**结论：自己拼链路 + 开源库，比买托管服务更划算，也更适合答辩讲清楚每一层在做什么。**

## 七、参考

- DeepSeek 定价：<https://api-docs.deepseek.com/zh-cn/quick_start/pricing/>
- 通义 Model Studio 定价：<https://help.aliyun.com/en/model-studio/model-pricing>
- 智谱 GLM 定价：<https://docs.bigmodel.cn/cn/guide/start/pricing>
- Gemini OpenAI 兼容：<https://ai.google.dev/gemini-api/docs/openai>
- Arctic-Text2SQL-R1（BIRD 68.9）：<https://ar5iv.labs.arxiv.org/html/2505.20315>
- OmniSQL（BIRD 63.17）：<https://aclanthology.org/2026.findings-acl.237.pdf>
- Vanna 开源仓库：<https://github.com/vanna-ai/vanna>
