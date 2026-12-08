# 获取大模型 API Key（SQLens 可执行清单）

> **抓取日期：2026-12-08**（价格与流程来自当天抓取的公开页面，各家调价很频繁，过期请以官方页为准）。
> **一句话结论**：首选 DeepSeek，`base_url=https://api.deepseek.com`、`model=deepseek-flash`，月费约 15–40 元；备选通义/智谱，断网用本机 Ollama。
> **红线**：key 只写进 `sqlens\.env`，**不要贴进对话、不要提交仓库、不要截图外发**。

本项目只需要一个「OpenAI 兼容的 `/chat/completions`」接口，换厂商只改 `.env` 四个变量，不动一行代码。
已有自检脚本 [scripts/check_llm.py](../scripts/check_llm.py)，会打印掩码后的 key、生成一条 SQL、跑护栏、报耗时与费用。

---

## 1. 首选方案：DeepSeek（国内直连、便宜、稳定）

### 1.1 注册与实名认证

| 步骤 | 做什么 | 备注 |
|---|---|---|
| 1 | 打开控制台 <https://platform.deepseek.com/> | 官方 API 控制台入口 |
| 2 | 用手机号注册并登录 | 中国 +86 手机号 |
| 3 | 完成实名认证（身份证） | 未实名时充值入口会被隐藏 |
| 4 | 认证通过后回到首页 | 头像 →「实名认证」/「账户设置」 |

> 实名这一步**官方文档页没有逐条写**，依据的是 2026-08 的第三方流程记录（[来源](https://m.php.cn/faq/2940290.html)，二手来源，以平台页面提示为准）。
> 国内生成式 AI 服务普遍要求实名，**这一步绕不过去**，别等到答辩前一天才发现。

### 1.2 充值（预付费）

| 项目 | 内容 | 来源 |
|---|---|---|
| 充值入口 | <https://platform.deepseek.com/top_up> | [错误码页的充值链接](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/) |
| 最低充值 | **¥10**（单笔） | [2026-08 流程记录](https://m.php.cn/faq/2940290.html)、[注册指南](https://skillhub.360.com/skills/deepseek-api-guide)（二手来源，以充值页档位为准） |
| 支付方式 | 支付宝 / 微信 | 同上 |
| 计费模式 | 按 token 后付费，从充值的余额里扣 | [扣费规则](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) |

**建议首次充 ¥20–35**：够跑完开发 + 答辩演示，且不用反复充值。

### 1.3 创建 API Key

| 步骤 | 做什么 |
|---|---|
| 1 | 打开 <https://platform.deepseek.com/api_keys> |
| 2 | 点「创建 API Key」 |
| 3 | 命名填 **`sqlens-dev`**（本地开发用）；答辩前可再建一个 `sqlens-demo`，出事能单独吊销 |
| 4 | **立刻复制并保存**——key 只显示一次，关掉窗口就再也看不到，只能重建 |
| 5 | 存到本机一个安全位置（如密码管理器）**或直接按第 4 节写进 `.env`** |

- key 形如 `sk-` 开头的一串字符，**不要**加引号、不要带空格（这两点是最常见的 401 来源）。
- 建议每个用途一个 key：`sqlens-dev`（本地）、`sqlens-demo`（答辩机），泄漏时只吊销一个。

### 1.4 计费方式与月费估算

**当前单价**（deepseek-flash，元 / 百万 token，2026-12-08 抓取，[官方定价页](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)）：

| 项目 | 空闲时段 | 高峰时段 |
|---|---|---|
| 输入（缓存未命中） | ¥1 | ¥2 |
| 输入（缓存命中） | ¥0.02 | ¥0.04 |
| 输出 | ¥4 | ¥8 |

- 高峰时段 = 北京时间**周一至周五 9:00–12:00、14:00–18:00**（不含法定节假日）；其余时间全是空闲时段，价格减半。
- 上课时间正好在高峰，晚上和周末跑就是半价——**这是本项目最省钱的开关**。

**按「每天 200 次问答、每次约 1500 输入 + 200 输出 token」估算**：

| 项 | 计算 | 结果 |
|---|---|---|
| 每天输入 | 200 × 1500 | 30 万 token |
| 每天输出 | 200 × 200 | 4 万 token |
| 每月输入（30 天） | 30 万 × 30 = 900 万 | ¥9（空闲）/ ¥18（高峰） |
| 每月输出 | 4 万 × 30 = 120 万 | ¥4.8（空闲）/ ¥9.6（高峰） |
| **小计** | — | **¥13.8 – ¥27.6 / 月** |
| **含自纠错与结论生成**（`SQLENS_MAX_REPAIR_ATTEMPTS=2`，平均按 1.5 倍调用算） | ×1.5 | **约 ¥20 – ¥42 / 月** |

> 取整：**预计月费 15–40 元**，充 ¥10–35 就够一两个月开发 + 答辩演示。
> 省钱技巧：系统提示词 + few-shot + 表结构每轮都重复，DeepSeek 会自动命中上下文缓存（¥0.02/M），**实际费用通常低于上表**。

> **实测校准（2026-12-08 本机自检）**：demo 表结构下 459 输入 + 29 输出 token ≈ **¥0.0006/次**，
> 按 200 次/天算约 **¥3–6/月**；真实项目表结构更大（多表 + 多列）时输入 token 会成倍上涨，
> 届时仍落在上面的 15–40 元区间内。

**让小费估算更准**：项目默认单价 0.14 / 0.28 美元每百万，输出价已过时（现为 ¥4/M ≈ $0.56）。在 `.env` 里补两行即可让自检脚本的费用数字可信：

```powershell
SQLENS_PRICE_IN_USD_PER_MTOK=0.14
SQLENS_PRICE_OUT_USD_PER_MTOK=0.56
```

### 1.5 权限与限额

| 问题 | 现状 | 来源 |
|---|---|---|
| 能不能只给这个 key 读权限/只允许某模型？ | **不能**。DeepSeek 的 key 是整账号权限，控制台未提供按 key 限定模型或权限 | 控制台功能，官方文档未提供该能力 |
| 能不能给单个 key 设月度额度？ | 控制台未提供；靠**账户余额**兜底 | 同上 |
| 并发限制 | `deepseek-flash` **2500 并发**，按**账号**计，与 key 无关；超了返回 429 | [限速与隔离](https://api-docs.deepseek.com/zh-cn/quick_start/rate_limit/) |
| 项目侧的兜底 | `.env` 里 `SQLENS_DAILY_BUDGET_USD`（默认 1.0 美元/天）防跑飞 | [app/config.py](../app/config.py) |

> 结论：既然不能按 key 限权，**建两个 key + 只看余额**就是最实际的做法；余额快没了平台会发提醒。

---

## 2. 备选方案

| 方案 | 控制台入口 | `SQLENS_LLM_BASE_URL` | 常用 `SQLENS_LLM_MODEL` | 要实名吗 | 有免费额度吗 |
|---|---|---|---|---|---|
| **通义千问**（DashScope 兼容模式） | <https://bailian.console.aliyun.com/> | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-flash`（更便宜）/ `qwen-plus`（更强） | **要**，未实名不发放免费额度 | 有，但**见下方警告** |
| **智谱 GLM** | <https://bigmodel.cn/console/overview> | `https://open.bigmodel.cn/api/paas/v4` | `glm-5.3-flash`（¥0.8 输入 / ¥2.8 输出） | **要**（未核实是否卡充值） | 当前定价表**未见**免费档，未核实 |
| **本地 Ollama** | <https://ollama.com/download> | `http://127.0.0.1:11434/v1` | `qwen3:4b` 或 `qwen2.5-coder:7b` | 不需要 | **完全免费**（只花电费），断网可用 |

**通义（Qwen）要点**

- 兼容模式地址与 model 名来自 [百炼 API 文档](https://help.aliyun.com/zh/model-studio/deepseek-api)（同一套 `compatible-mode/v1` 路径）。
- 新人免费额度规则（[官方说明](https://help.aliyun.com/zh/model-studio/new-free-quota)）：每模型约 **100 万 token、有效期 90 天、仅华北2（北京）地域**，需先实名认证，自动发放、不跨模型共享。
- ⚠️ **坑**：官方「已下架的免费额度」清单里，**2026-10-29 起已包含 `qwen-plus`、`qwen-flash`** 等大批旧模型。也就是说新用户很可能**领不到**这两个主力型号的免费额度了——**以控制台「免费额度」页的实际显示为准**，别按网上的"7000 万 token"预期规划。
- 计费按单次请求的输入长度阶梯计价，[官方定价页](https://help.aliyun.com/zh/model-studio/model-pricing)（页面需登录/JS 渲染，具体单价**未核实**）。

**智谱（GLM）要点**

- 当前主力型号是 **GLM-5.x 系列**（[官方定价](https://docs.bigmodel.cn/cn/guide/start/pricing)）：`glm-5.3-flash` ¥0.8 / ¥2.8 每百万 token，`glm-5.4` ¥8 / ¥28。
- ⚠️ **坑**：项目 `.env.example` 里给的 `glm-4-flash` 是**旧型号**，当前模型列表已不再列出（[模型概览](https://docs.bigmodel.cn/cn/guide/start/model-overview)），照抄大概率报模型不存在——请改用 `glm-5.3-flash`。
- 早期 GLM-4-Flash 曾长期免费，但**现在定价表未标免费**；是否有新用户赠送额度**未核实**，以控制台余额为准。
- API Key 位置：<https://bigmodel.cn/usercenter/proj-mgmt/apikeys>。

**本地 Ollama（零成本、断网兜底）要点**

- 装完后 `ollama pull qwen3:4b`，服务默认监听 `11434`；OpenAI 兼容路径是 `/v1`，`api_key` 随便填（会被忽略），见 [官方兼容说明](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx)。
- 16 GB 内存的笔记本上建议 **≤7B**；答辩前录一条离线演示更稳妥（见 [model-selection.md](model-selection.md)）。

---

## 3. 安全要求（重点，请逐条照做）

1. **不要把 key 贴进任何对话**（包括跟 AI 助手、同学群、答疑群）。
2. **不要提交到 git**：项目 `.gitignore` 已经排除了 `.env`，**但只排除 `.env` 这个名字本身**——`.env.bak`、`.env.txt`、`env 副本.md` 都**不**被忽略，会直接进仓库。
3. **不要截图**把 key 发给别人，也不要写进论文/答辩 PPT。
4. **只写进 `sqlens\.env`**（本机文件，不入库）。
5. **如果已经泄漏**（贴过群、发过截图、提交过仓库）：立刻去 <https://platform.deepseek.com/api_keys> **删除该 key 并新建一个**，然后按第 4 节重写 `.env`；余额被盗刷只能靠这一步止血。

`.gitignore` 中的相关行（[文件](..\.gitignore)）：

```text
.env
```

---

## 4. 验证步骤（三条命令 + 期望输出）

在项目根目录 `D:\DeepSeek Harness\GZQ1\sqlens` 下操作。**先把 key 复制到剪贴板，再执行命令 1**。

### 命令 1：写入 `.env`（key 用占位符，执行时替换）

```powershell
cd "D:\DeepSeek Harness\GZQ1\sqlens"

# 备份到「项目外」，避免 .env.bak 被 git 收走
Copy-Item .\.env "$env:TEMP\sqlens-env-backup.txt" -Force

# 把下面这行的占位符换成你自己的 key（粘贴时不要带引号和空格）
$key = "sk-把-key-粘到这里"

# 保留已有的 META_DSN / 护栏等配置，只替换 LLM 与价格这几项
$lines = Get-Content .\.env -Encoding utf8 | Where-Object { $_ -notmatch '^SQLENS_(LLM_|PRICE_)' }
$lines = @("# SQLens 本地配置（本文件已被 .gitignore 排除，切勿入库）") + $lines
$lines += "SQLENS_LLM_MODE=live"
$lines += "SQLENS_LLM_BASE_URL=https://api.deepseek.com"
$lines += "SQLENS_LLM_API_KEY=$key"
$lines += "SQLENS_LLM_MODEL=deepseek-flash"
$lines += "SQLENS_PRICE_IN_USD_PER_MTOK=0.14"
$lines += "SQLENS_PRICE_OUT_USD_PER_MTOK=0.56"
$lines | Set-Content .\.env -Encoding utf8
```

> 为什么第一行要放一句注释？Windows PowerShell 5.1 的 `-Encoding utf8` 会写 BOM，
> BOM 会让**第一条配置名的开头多一个不可见字符**，`SQLENS_LLM_MODE` 就读不到 → 程序静默退回 mock。
> 把注释放第一行，BOM 就落在注释上，不影响任何配置。

### 命令 2：确认写入正确（不打印完整 key）

```powershell
cd "D:\DeepSeek Harness\GZQ1\sqlens"
$k = (Select-String -Path .\.env -Pattern "^SQLENS_LLM_API_KEY=(.*)$").Matches[0].Groups[1].Value.Trim()
"key 长度 = $($k.Length)（正常 30+），前缀 = $($k.Substring(0,6))…"
Select-String -Path .\.env -Pattern "^SQLENS_(LLM_MODE|LLM_BASE_URL|LLM_MODEL)=" | ForEach-Object { $_.Line }
```

期望：长度 30 以上、前缀是 `sk-`、三行分别是 `live` / `https://api.deepseek.com` / `deepseek-flash`。

### 命令 3：跑自检

```powershell
cd "D:\DeepSeek Harness\GZQ1\sqlens"
.\.venv\Scripts\python scripts\check_llm.py
```

> 若控制台中文变乱码，先执行 `chcp 65001` 再看输出。

### 期望输出（成功）

```text
============================================================
模式      : live
base_url  : https://api.deepseek.com
model     : deepseek-flash
api_key   : sk-xxxx…
============================================================

问题：各区域的销售金额是多少，按从高到低排
SQL ：SELECT "区域" AS "区域", ROUND(SUM(CAST("金额" AS DOUBLE)), 2) AS "销售额" FROM "sales" GROUP BY 1 ORDER BY 2 DESC LIMIT 50
耗时：1600 ms
token：输入 520 / 输出 48
护栏：通过
费用：$0.000099（约 0.0007 元）
```

判定标准（三条全中才算成功）：

1. `模式 : live` —— **如果显示 `mock`，说明 key 没读到或第一行被 BOM 破坏了**，回命令 2 检查。
2. 打印出了一条 `SELECT ... FROM "sales"`。
3. `护栏：通过`，且退出码 0。

> `base_url` 只写到域名即可（`https://api.deepseek.com`），代码会自动补 `/chat/completions`。
> 沿用旧写法 `https://api.deepseek.com/v1` 也能用，但**千万别**写成 `.../v1/chat/completions`，
> 会被拼成 `/v1/chat/completions/chat/completions` 而 404。

### 常见失败与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `调用失败：模型返回 401` | key 错、多了空格/引号、已被吊销 | 重新复制 key；确认 `$key` 没有引号；仍不行就新建 key |
| `调用失败：模型返回 402` | 余额不足 | 去 <https://platform.deepseek.com/top_up> 充值 |
| `调用失败：模型返回 429` | 并发或速率超限（账号级） | 降低并发（`SQLENS_THREADS`）、加退避重试、错峰跑 |
| `调用失败：模型返回 400/422`，提示 model 不存在 | **model 名写错**（最常见的 `deepseek-chat` 已停用） | 改成 `deepseek-flash` |
| `调用失败：模型返回 404` | `base_url` 多写了路径（如 `/v1/chat/completions`）或拼错 | 只写到 `https://api.deepseek.com` |
| `调用失败：... timeout / ConnectError` | 网络不通、代理干扰、base_url 写错 | 确认能打开 <https://platform.deepseek.com/>；base_url 用 `https://api.deepseek.com`；关掉系统代理再试 |
| `模式 : mock`（虽然填了 key） | `.env` 首行被 BOM 污染 / `.env` 不在项目根 / key 为空 | 按命令 1 重写；确认文件名是 `.env` 不是 `.env.txt` |

错误码含义以官方为准：[DeepSeek 错误码](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/)（401 认证失败、402 余额不足、429 超限、500/503 服务端故障）。

---

## 5. 收尾：回传的字段（只报这三项，**不要带 key**）

配好并自检通过后，把下面三行发给帮你搭项目的同学 / AI 助手即可：

| 字段 | 本次填写值 |
|---|---|
| 厂商 | DeepSeek |
| `SQLENS_LLM_BASE_URL` | `https://api.deepseek.com` |
| `SQLENS_LLM_MODEL` | `deepseek-flash` |

> 换备选方案就照第 2 节的表格替换对应两项；key 永远留在自己机器的 `.env` 里。

---

## 6. 最容易踩的五个坑（速查）

1. **`deepseek-chat` 已经停用**：官方更新日志写明 `deepseek-chat` / `deepseek-reasoner` 于 **2026-07-24** 停止使用（[更新日志](https://api-docs.deepseek.com/zh-cn/updates/)），当前只列 `deepseek-flash` 与 `deepseek-v4-pro`。项目默认值还是旧名字，**必须显式填 `SQLENS_LLM_MODEL=deepseek-flash`**。
2. **必须先实名再充值**，否则充值入口是灰的/隐藏的。
3. **key 只显示一次**，关掉创建弹窗就找不回来，只能重建。
4. **BOM 会让第一行配置失效**，最容易的症状就是"我明明写了 live，脚本却显示 mock"。
5. **免费额度会下架/过期**：通义的旧模型免费额度已下架、GLM-4-Flash 已不在模型列表——**别把免费额度写进答辩方案的风险假设里**，兜底永远是本机 Ollama。

---

## 参考

- DeepSeek 首次调用 API：<https://api-docs.deepseek.com/zh-cn/>
- DeepSeek 模型与价格：<https://api-docs.deepseek.com/zh-cn/quick_start/pricing/>
- DeepSeek 错误码：<https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/>
- DeepSeek 更新日志（`deepseek-chat` 停用时间）：<https://api-docs.deepseek.com/zh-cn/updates/>
- DeepSeek 限速与隔离（并发 2500）：<https://api-docs.deepseek.com/zh-cn/quick_start/rate_limit/>
- 通义百炼新人免费额度：<https://help.aliyun.com/zh/model-studio/new-free-quota>
- 通义百炼定价：<https://help.aliyun.com/zh/model-studio/model-pricing>
- 智谱 API 定价：<https://docs.bigmodel.cn/cn/guide/start/pricing>
- 智谱模型概览：<https://docs.bigmodel.cn/cn/guide/start/model-overview>
- Ollama OpenAI 兼容：<https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx>
- 实名/最低充值 ¥10（二手来源，2026-08）：<https://m.php.cn/faq/2940290.html>
