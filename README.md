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

打开 <http://127.0.0.1:8000>，把 `data/demo/sales.csv` 拖进左栏，问：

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
SQLENS_LLM_MODEL=deepseek-chat
```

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

---

## 7. 三个设计决定（答辩时会被问）

1. **不信任模型生成的 SQL。** 所有 SQL 进执行层前必须过 `guard.py`：
   只允许单条 `SELECT/WITH`；只能访问当前数据源里真实存在的表；
   禁止 `read_csv`/`read_parquet` 这类文件函数（否则一条 SELECT 就能读整台机器）；
   函数走白名单；无 `LIMIT` 的查询自动收口到 500 行。
2. **纠错要有上限，且要分类。** 语法/字段错误回灌报错重写；空结果先放宽条件；
   最多 2 次，超过就如实报告失败，并把失败写进 trace 与评测——这比"无限重试"更真实。
3. **评测用执行等价，不用字符串比对。** 把生成的 SQL 与标准 SQL 各跑一遍，
   比较结果集（忽略行序、统一精度）。中文问题很难为每条都写死一份"标准 SQL 文本"。

---

## 8. 云端部署（答辩前）

本地开发不需要 Docker；部署时用：

```bash
# 服务器上（Ubuntu 22.04 起）
git clone <你的仓库> && cd sqlens
cp .env.example .env      # 改 SQLENS_LLM_MODE 等
docker compose up -d --build
```

`docker-compose.yml` 已把 `data/` 挂到宿主机，容器重建不丢数据。
若用 Nginx 反代，注意为 `/api/chat` 关闭缓冲：

```nginx
location /api/chat {
    proxy_pass http://127.0.0.1:8000;
    proxy_buffering off;
    proxy_read_timeout 120s;
    proxy_set_header Connection '';
    proxy_http_version 1.1;
}
```

拿到公网地址后，答辩现场只需要一个浏览器。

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
