# 析数俱测 · 基于 API 的数据分析与测试系统

> 代码目录、Python 包与环境变量前缀沿用英文短名 `sqlens` / `SQLENS_`，
> 对外显示名统一为「析数俱测」——路径里带中文会给部署和打包添麻烦。

面向"不会写 SQL 的人"的数据分析网页端：**上传数据 → 中文提问 → 生成 SQL → 执行 → 图表 → 轨迹与评测**。
每个答案都附带证据：SQL 可读可改、命中的字段可查、耗时与花费可见、答错时能说清错在哪一步。

当前是毕业设计的第一阶段骨架（P0），已经可以端到端跑通，且**默认不需要任何 API key**。

> **已验证（2026-12-07，本机）**：33 项测试全部通过；上传 5000 行 CSV → 剖析 8 个字段；
> 三类提问（分组/趋势/纠错）均返回 SQL、结果与图表；自动评测 16 条用例通过 13 条（81.2%），
> 平均耗时 23 ms。失败集中在“比率计算 / 条件过滤 / 去重计数”——正是离线规则引擎的能力边界，
> 恰好可以作为答辩时“失败归因”的真实素材。

---

## 1. 现在就能跑通什么

| 能力 | 状态 | 说明 |
|---|---|---|
| CSV / Parquet 上传与结构剖析 | ✅ | 字段类型、空值率、基数、样例值 |
| 中文提问 → SQL → 执行 → 图表 | ✅ | 默认 mock 规则引擎；接真实模型只需三行配置 |
| SQL 只读护栏 | ✅ | 单语句、表白名单、函数白名单、禁文件函数、行数上限 |
| 执行失败自动纠错 | ✅ | 最多 2 次，带错误回灌 |
| 编辑 SQL 重跑 | ✅ | 与对话共用同一套护栏 |
| 执行轨迹（trace） | ✅ | 每个阶段的耗时与说明落库，可回放 |
| 自动评测（执行等价） | ✅ | 18 条中文用例，输出准确率、分组指标、失败归因 |
| 云端部署 | ⏳ | Dockerfile 与 compose 已备好，答辩前部署 |

> 默认 `mock` 模式是一个**离线规则引擎**：它用中文语义词典把问题映射成 SQL，
> 目的是让整条链路在没有网络、没有预算的情况下也能完整演示。
> 页面左上角会明确显示「离线模拟」——不把规则引擎伪装成模型。

---

## 1.5 这一版新增的能力（2026-12-08）

- **登录**：页面登录框（默认 `admin` / `123`，可用 `SQLENS_ADMIN_USER` / `SQLENS_ADMIN_PASSWORD` 改）。
- **数据概览**：问“这些数据代表什么 / 这表是干啥的 / 有哪些字段”，不生成 SQL，直接解释结构 + 8 行预览。
- **追问**：支持“那用饼图呢”“能否在原来表中加一个柱状图”——沿用上一轮口径，图表类型按你说的来。
- **相对时间**：“近 30 天 / 最近 7 天”能正确生成 `WHERE 日期 >= CURRENT_DATE - INTERVAL N DAY`。
- **边界应答**：预测类（接下来会怎样）、写操作（改数据）、跨数据源对比、乱码输入，都会给出明确说明而不是“答不了”。
- **管理后台**：概览 / 问答记录（可展开每一步）/ 数据源 / 评测四个 Tab。
- **统计**：12 个方法，含 Mann-Whitney U 与 Wilcoxon 符号秩（非参数）。
- **导出**：结果 CSV（带 BOM）与 PNG；表头可排序；类目多时自动加缩放。
- **安全**：单 IP 限流 240/分钟；删除数据源时连同原始上传文件一起清理。
## 2. 快速开始

```powershell
cd sqlens
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# 生成演示数据（中文表头的销售明细 + 选课记录）
.\.venv\Scripts\python scripts\seed_data.py

# 启动
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

打开 <http://127.0.0.1:8000>，用 **admin / 123** 登录（可在 `.env` 里用 `SQLENS_ADMIN_USER` / `SQLENS_ADMIN_PASSWORD` 改），
把 `data/demo/sales.csv` 拖进左栏，问：

- 按区域统计销售金额
- 各渠道的订单数量
- 每月销售金额的变化趋势
- 重试演示：各品类的销售金额（会故意错一次，展示纠错）

接口文档：<http://127.0.0.1:8000/docs>

---

## 3. 接真实模型

复制 `.env.example` 为 `.env`，改成：

```ini
SQLENS_LLM_MODE=live
SQLENS_LLM_BASE_URL=https://api.deepseek.com/v1
SQLENS_LLM_API_KEY=sk-xxxxxxxx
SQLENS_LLM_MODEL=deepseek-flash
```

> `deepseek-chat` / `deepseek-reasoner` 已于 2026-07 停用，当前主力型号是 `deepseek-flash`。
> 完整获取步骤见 [docs/get-api-key.md](<docs/get-api-key.md>)。
>
> **写 `.env` 时注意 BOM**：PowerShell 5.1 的 `Set-Content -Encoding utf8` 会写入 BOM，
> 导致第一行的键被忽略（`live` 会悄悄退回 `mock`）。让第一行是注释即可规避。

任何 **OpenAI 兼容**的 `/chat/completions` 接口都可以：DeepSeek、通义千问兼容模式、
本地 Ollama（`http://127.0.0.1:11434/v1`）、vLLM、OneAPI 等。换模型不改一行代码。

选型依据、比价与轻量模型（含 7B 本地模型在 CPU 上的实测速度参考）见
[docs/model-selection.md](<docs/model-selection.md>)。

拿到 key 后先跑自检，确认 key、模型名、SQL 生成、护栏都正常：

```powershell
.\.venv\Scripts\python scripts\check_llm.py
```

---

## 4. 元数据库：SQLite（默认）或本机 MySQL

运行时有两套存储，职责不同，不要混淆：

| 存储 | 存什么 | 默认 |
|---|---|---|
| DuckDB（每个数据源一个 `.duckdb` 文件） | 用户上传的**业务数据**，查询就在它上面跑 | 必有 |
| SQLite / MySQL | 应用自身的**元数据**：数据源登记、执行轨迹、评测报告 | SQLite，可切 MySQL |

用 MySQL 的好处是能在 Navicat 里直接看表、出 ER 图、写进论文的“数据库设计”章节。

### 切到本机 MySQL

```powershell
# 1) 启动服务（需要管理员权限的终端）
net start MySQL80

# 2) 建库建表（脚本会建 sqlens 库、三张表，并自检连通性）
.\.venv\Scripts\python scripts\init_mysql.py --dsn "mysql://root:你的密码@127.0.0.1:3306/sqlens" --write-env

# 3) 重启服务
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

`GET /api/health` 里的 `meta_backend` 会从 `sqlite` 变成 `mysql`。

也可以不用脚本：在 Navicat 里新建名为 `sqlens` 的库，然后执行
[deploy/mysql/schema.sql](<deploy/mysql/schema.sql>)。表结构：

- `datasource`：一次上传一行，`profile_json` 存字段剖析结果；
- `trace`：一条提问一行，`sql_text` 是最终 SQL，`steps_json` 是各阶段耗时；
- `eval_run`：一次评测一行，`report_json` 是准确率与失败用例。

> 生产/答辩环境建议单独建一个只有 `SELECT/INSERT/UPDATE/DELETE` 权限的账号，
> schema.sql 末尾有注释好的 SQL。

## 5. 目录结构

```
sqlens/
├─ app/
│  ├─ main.py          # FastAPI 入口、路由挂载、健康检查
│  ├─ config.py        # 全部配置（SQLENS_ 前缀环境变量）
│  ├─ store.py         # SQLite：数据源、轨迹、评测记录
│  ├─ duck.py          # DuckDB：上传落库、结构剖析、受限执行
│  ├─ guard.py         # SQL 只读护栏（sqlglot AST 校验）
│  ├─ llm.py           # LLM 抽象：live(OpenAI 兼容) / mock(规则引擎)
│  ├─ nl2sql.py        # 编排：检索 → 生成 → 校验 → 执行 → 纠错 → 结论
│  ├─ chart.py         # 图表推荐（按结果集形状，不调模型）
│  ├─ evals.py         # 执行等价评测与分组报告
│  └─ api/             # 路由：datasources / chat(SSE) / sql / traces / eval
├─ web/index.html      # 单文件前端（无构建、只有 ECharts 一个 CDN 依赖）
├─ evalsets/           # 评测用例（JSONL）
├─ scripts/seed_data.py
├─ tests/              # 护栏 / 编排 / HTTP 契约测试
├─ Dockerfile · docker-compose.yml
└─ requirements.txt
```

---

## 6. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 状态、当前模型、统计 |
| POST | `/api/datasources` | 上传文件（multipart，字段 `file`），返回剖析结果 |
| GET | `/api/datasources` | 数据源列表 |
| POST | `/api/chat` | **SSE 流式**：检索→生成→校验→执行→结论 |
| POST | `/api/sql/validate` | 单独校验 SQL 是否只读、是否越权 |
| POST | `/api/sql/execute` | 限额执行（供"编辑后重跑"） |
| GET | `/api/traces/{id}` | 取一次提问的完整轨迹 |
| POST | `/api/eval/run` | 发起一次评测（后台线程） |
| GET | `/api/eval/reports/{id}` | 轮询评测报告 |
| GET | `/api/eval/reports/latest` | 最近一次完成的评测 |
| POST | `/api/stats/*` | 统计与模拟，共 10 个方法，见 §14 |

> 鉴权：在 `.env` 里设置 `SQLENS_API_TOKEN` 后，除 `/api/health` 外所有接口都要带
> `Authorization: Bearer <token>`；留空则不校验（仅限本地）。前端会提示输入一次并记住。

---

## 7. 四个设计决定（答辩时会被问）

1. **不信任模型生成的 SQL。** 所有 SQL 进执行层前必须过 `guard.py`：
   只允许单条 `SELECT/WITH`；只能访问当前数据源里真实存在的表；
   禁止 `read_csv`/`read_parquet` 这类文件函数（否则一条 SELECT 就能读整台机器）；
   函数走白名单；无 `LIMIT` 的查询自动收口到 500 行。
2. **纠错要有上限，且要分类。** 语法/字段错误回灌报错重写；空结果先放宽条件；
   最多 2 次，超过就如实报告失败，并把失败写进 trace 与评测——这比"无限重试"更真实。
3. **评测用执行等价，不用字符串比对。** 把生成的 SQL 与标准 SQL 各跑一遍，
   比较结果集（忽略行序、统一精度）。中文问题很难为每条都写死一份"标准 SQL 文本"。
4. **结果出来之后还要再查一遍（验证层）。** 护栏只管"SQL 安全"，管不了"SQL 答错"。
   `app/verify.py` 用可解释的规则核对意图与结构：要占比却没有除法、要筛选却没有 WHERE、
   要字段却没有引用、结果为空、聚合没有 GROUP BY——命中就降级为 `warn` 或 `suspect`，
   并在结论后面加 ⚠ 提示。实测 12 个问题里，5 个答错的全部被标记，5 个答对的无一误报。

---

## 8. 云端部署（答辩前）

部署包已经备好，完整步骤见 [deploy/README.md](<deploy/README.md>)。服务器到手后是四条命令：

```bash
sudo mkdir -p /opt && cd /opt
sudo git clone https://github.com/cszi666/xishu-juce.git xishujuce
cd xishujuce && sudo bash deploy/install.sh      # 装 Docker / Compose / 时区

cd deploy && cp .env.prod.example .env.prod      # 填令牌与密码
sudo bash deploy.sh                              # 构建 + 启动 + 健康检查
```

`deploy/` 里包含：三容器编排（app + mysql + nginx）、关缓冲的 Nginx 配置、
幂等的部署脚本、备份脚本。本地的 `docker-compose.yml` 只是单机开发用的简化版。

拿到公网地址后，答辩现场只需要一个浏览器。

### 上云前必须确认的五件事

| # | 检查项 | 不做的后果 |
|---|---|---|
| 1 | `.env` 设置 `SQLENS_API_TOKEN`（长随机串） | 接口裸奔，任何人可上传/查询 |
| 2 | 数据目录用相对路径（本仓库已改） | 换机器后所有数据源打不开 |
| 3 | `--workers 1`（DuckDB 单进程写） | 多 worker 争抢同一个库文件，随机报错 |
| 4 | Nginx 对 `/api/chat` 关缓冲 | SSE 卡住，页面半天不出字 |
| 5 | 定期清理 `data/uploads/` | 磁盘被上传文件塞满 |

---

## 9. 测试

```powershell
.\.venv\Scripts\python -m pytest tests -q -p no:cacheprovider
```

覆盖：护栏拦截（9 类危险语句 + 文件函数 + 跨库 + CTE）、上传剖析、编排链路、
纠错路径、SSE 契约、trace 查询、评测报告。当前 33 项全部通过。

## 10. 本机环境说明（沙箱限制与离线安装）

这台机器有三个与代码无关、但会挡住新手的坑，记录在此以免重复踩：

1. **pip 装包会 "卡住" 甚至报 PermissionError**：沙箱对系统临时目录下新建的子目录没有写权限，
   pip 解压 wheel 时写 `%TEMP%\...\pip-unpack-*` 失败。典型报错：
   `PermissionError: ... \dsh-XXXX\pip-unpack-...\xxx.whl.metadata`。
   **不是网络慢，也不是源的问题**。绕开方式见第 3 条。
2. **pythonhosted 的 wheel 直链会挂住**，而镜像源（清华 TUNA）可用，速率约 0.1–6 MB/s。
   因此下载统一走 `scripts/fetch_wheel.py`。
3. 本项目的 `.venv` 是用 `D:\Anaconda3\envs\torch_gpu\python.exe`
   以 `--without-pip --system-site-packages` 建的（该 conda 环境已自带 FastAPI/pydantic/httpx/pytest），
   再用手写脚本把 `duckdb`、`sqlglot` 两个 wheel 解压进 `site-packages`：

   ```powershell
   python scripts\fetch_wheel.py .venv\Lib\site-packages https://pypi.tuna.tsinghua.edu.cn/simple duckdb sqlglot
   ```

   换到一台网络正常的电脑上，直接 `pip install -r requirements.txt` 即可，不需要上面这些绕过。

---

## 11. 版本备份（Git / GitHub）

```powershell
git log --oneline              # 看提交
git status                     # 看改动
git add -A
git commit -m "feat: 说明这次改了什么"
git push -u origin main        # 首次推送需要先在 GitHub 建好空仓库
```

`.gitignore` 已排除 `.venv/`、`data/`、`wheels/`、`.env` 等不该进仓库的东西，
仓库体积约 60 KB。提交前请确认 `.env` 没有被误加（里面有 API key）。

## 12. 已知限制（写进论文"不足与展望"）

- mock 规则引擎只覆盖常见的聚合/分组/趋势问法，不是通用 NL2SQL；
- 只支持单表为主的查询，多表 JOIN 依赖模型自身能力，未做关系推断；
- 语义层（指标口径）尚未实现，同名指标可能口径不一致；
- 评测集只有 18 条，统计意义有限，后续扩到 100+ 并做人工复核；
- 无鉴权、无并发限流，公网部署前必须加反向代理与访问控制。
## 13. 数据集来源与获取

现成的演示数据在 `data/demo/`（脚本生成的中文销售数据 + 选课数据）。
真实公开数据集的清单、可直链下载的地址、需要登录的获取步骤，见
[docs/datasets.md](<docs/datasets.md>)。

其中实测最快的一份是**天猫订单样本**（2.8 万行、中文列名、Gitee 直链、约 200 KB/s）：

```bash
curl -L -o tmall.csv "https://gitee.com/linktime-cloud/example-datasets/raw/main/airbyte/tmall-order-sample.csv"
```

## 14. 统计分析模块

除了"用中文问数"，系统还能对数据做**统计检验与模拟**，并且每个结论都附带不确定性
（p 值、置信区间、效应量）——这是"分析"与"看个大概"的分界线。

| 方法 | 接口 | 用途 | 输出要点 |
|---|---|---|---|
| 描述统计 | `POST /api/stats/describe` | 均值/中位数/标准差/偏度/分位数 | 每列一行指标 |
| t 检验 | `POST /api/stats/ttest` | 两组均值差异（Welch） | t、p、Cohen's d、差值 95% CI |
| 方差分析 | `POST /api/stats/anova` | 多组均值差异 | F、p、η² |
| 卡方检验 | `POST /api/stats/chi2` | 两个分类变量的关联 | χ²、df、Cramér's V、列联表 |
| 相关分析 | `POST /api/stats/correlation` | 皮尔逊 / 斯皮尔曼 | r、p、n、散点图 |
| 线性回归 | `POST /api/stats/regression` | 一元/多元 OLS | 系数、标准误、p、95% CI、R²；单变量时附带拟合线与 95% 预测区间 |
| Bootstrap | `POST /api/stats/bootstrap` | 均值/中位数/标准差的重抽样区间 | 估计值 + 置信区间 + 分布图 |
| 蒙特卡洛 | `POST /api/stats/simulation` | 按分布模拟 N 次 | 均值、5%–95% 区间、超阈值概率 |
| 功效分析 | `POST /api/stats/power` | 最小样本量 / 实际功效 | 每组所需 n 或达到的功效 |
| QQ 图 | `POST /api/stats/qq` | 判断分布是否接近正态 | 理论/样本分位数点、参考线、偏度提示 |

**统一返回结构**（前端可直接渲染，不需要为每个接口写一套逻辑）：

```json
{
  "kind": "ttest",
  "statistic": 2.31, "p_value": 0.0412, "effect_size": 0.62,
  "summary_cn": "「华东」均值 120.5（n=3），「华北」均值 50.0（n=2）；p = 0.0412，……",
  "chart": {"type": "boxplot", "categories": ["华东", "华北"], "boxes": [[...]]},
  "warnings": ["样本量偏小（n=5），结论不稳定，建议补充数据。"]
}
```

`chart.type` 有六种：`bar` / `histogram` / `scatter` / `boxplot` / `qq` / `band`；为 `null` 时只出表格。

**示例**：

```bash
curl -s -X POST http://127.0.0.1:8000/api/stats/ttest \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $SQLENS_API_TOKEN" \
  -d '{"datasource_id":"ds_x","table":"sales","value_col":"金额","group_col":"区域","group_a":"华东","group_b":"华南"}'
```

**正确性怎么保证**：`tests/test_stats.py` 把 t 检验、方差分析、相关系数、回归、Bootstrap、
功效分析的结果逐项与 `scipy` / `statsmodels` 对拍，并校验"未知字段必须报错"。
写论文时可以直接引用这条测试作为"结果可信"的证据。

**解释口径**：所有 `summary_cn` 都遵守两条纪律——显著不等于重要（必须同时给效应量），
相关不等于因果（结论里不会出现"导致""因为"）。
