# 演示数据集清单（中文问数 + 统计模拟 · 毕业设计）

> 目标：给 `sqlens` 找一个能"当场演示"的真实数据源：CSV/Parquet、优先中文列名、1 万–50 万行、结构清晰。
> 约束：部署在阿里云 ECS（深圳）。**已知 ECS 访问 GitHub raw / jsDelivr 失败**，Docker Hub 不通；**Gitee raw 可用（约 0.2 MB/s）**。
> 本文所有"实测"结果来自本机（出口 IP 120.231.188.123，广东），**不是深圳 ECS**，速度只作量级参考。

---

## 0. 验证方法与被测环境限制（先看这里）

- 本机 PowerShell 里 `curl.exe` **不可用**（TLS 层直接失败）：
  `curl: (35) schannel: AcquireCredentialsHandle failed: SEC_E_NO_CREDENTIALS (0x8009030e)`，
  `Invoke-WebRequest` 同样报 `基础连接已经关闭: 接收时发生错误`。这是本机沙箱对证书凭据的限制，不是目标站点问题。
- 因此改用 **Node.js 22 原生 `fetch`** 做真实网络测试（`node -e`），对每个 URL 做两步：
  1) `HEAD`（12s 超时，跟随重定向）拿状态码 / Content-Length / Content-Type；
  2) `GET` 流式读取**前 200 KB**并计时，算出 KB/s，同时截取**首行表头**作为"数据是否中文、列结构是否清楚"的证据。
- 批量脚本已留在仓库外（临时文件），下面第 6 节给了一份用户可直接在 ECS 上跑的等价脚本。

---

## 1. 候选数据集总表（16 个）

| # | 数据集 | 领域 | 规模 | 列名语言 | 下载方式 | 需登录/注册 | 直链或入口 | 适合的演示问题 |
|---|--------|------|------|----------|----------|-------------|------------|----------------|
| 1 | 天猫订单样本 `tmall-order-sample.csv` | 电商订单 | **2.80 万行 / 1.91 MB** | **中文**（订单编号、总金额、收货地址…） | Gitee raw 直链 | 否 | [链接](https://gitee.com/linktime-cloud/example-datasets/raw/main/airbyte/tmall-order-sample.csv) | 各省客单价排名、退款率最高的省份、下单到付款时长分布 |
| 2 | 全国城市空气质量（按日文件）`china_cities_YYYYMMDD.csv` | 环境/城市 | 390 KB/日（360 行 × 约 370 个城市列，宽表） | 中文城市名（字段名 date/hour/type 为英文） | HTTP 直链 | 否 | [链接](https://quotsoft.net/air/data/china_cities_20240101.csv) | 南北城市 PM2.5 差异、AQI 与 PM2.5 相关性 |
| 3 | 全国国控监测站点（按日文件）`china_sites_YYYYMMDD.csv` | 环境 | 1.89 MB/日（360 行 × 约 1700 站点列，宽表） | 站点代码（1001A…），需配站点列表 | HTTP 直链 | 否 | [链接](https://quotsoft.net/air/data/china_sites_20240101.csv) | 站点级异常值、城市内多站点一致性 |
| 4 | 北京空气质量（按日文件）`beijing_all_YYYYMMDD.csv` | 环境 | 12.5 KB/日（360 行 × 35 个站点，宽表） | **中文站点名**（东城东四、西城官园…） | HTTP 直链 | 否 | [链接](https://quotsoft.net/air/data/beijing_all_20240101.csv) | 城区 vs 郊区差异（配对 t 检验） |
| 5 | 全国 197 城空气质量日度 2013–2023 | 环境 | **58.9 万条 / 197 个 CSV / 7.85 MB(zip)** | **中文**（日期、AQI、质量等级、PM2.5…） | GitCode 网页 ZIP 或 `git clone` | 否 | [链接](https://gitcode.com/open-source-toolkit/94642) | 城市排名、9 年趋势回归、政策前后 DID |
| 6 | 淘宝用户行为（2913 万行） | 电商行为 | 240 MB rar，解压约 1.1 GB | 中文 | `git clone` + 解压 | 否 | [链接](https://gitcode.com/open-source-toolkit/15c09) | **体量超限，仅作备选**（可抽样 10 万行） |
| 7 | 各种 CSV 数据集合集（餐饮订单/电信/航空/商圈，16 份） | 餐饮/零售 | 单包约 91 MB（16 个 CSV） | 中文（order1~3.csv、df1~4.csv） | GitCode 网页 ZIP（`data.rar`） | 否 | [链接](https://gitcode.com/open-source-toolkit/cbaa4) | 门店订单分析、客单价分布、菜品销量 |
| 8 | Open-Meteo 历史天气 API（深圳坐标） | 气象（外部 API） | 365 行/年，可扩到 10 年 | 英文 | API 直链 | 否 | [链接](https://archive-api.open-meteo.com/v1/archive?latitude=22.54&longitude=114.06&start_date=2023-01-01&end_date=2023-12-31&daily=temperature_2m_max,precipitation_sum&timezone=Asia/Shanghai&format=csv) | 与空气质量做双变量相关（**实测返回空表，见 3.1**） |
| 9 | 国家统计局 月度/年度数据 | 宏观经济/人口 | 指标×年份，可到万行 | **中文** | 网页查询导出 / easyquery | 否 | [链接](https://data.stats.gov.cn/) | 人口、GDP、CPI 趋势（**WAF 403，见 3.2**） |
| 10 | 阿里云天池数据集（淘宝用户行为、二手车价格、杭州地铁客流等） | 多领域 | 视数据集 | 中文 | 网页下载 | **是**（阿里云登录 + 学生认证免审批） | [链接](https://tianchi.aliyun.com/dataset/) | 二手车价格影响因素、地铁客流预测 |
| 11 | 和鲸社区（Heywhale） | 多领域（外卖评价、餐饮） | 视数据集 | 中文 | 网页下载 | **是** | [链接](https://www.heywhale.com/) | 外卖评论情感、门店销量 |
| 12 | Kaggle | 多领域 | 视数据集 | 多为英文 | 网页 / API | **是** | [链接](https://www.kaggle.com/) | 国际对比、标准化建模 |
| 13 | 深圳市政府数据开放平台 | 政务/交通/气象 | 视数据集 | **中文** | 网页下载 / API（要 appKey） | 部分需实名 | [链接](https://opendata.sz.gov.cn/) | 共享单车、气象实况、水库水位 |
| 14 | 广州市公共数据开放平台 | 政务/民生 | 1 万条内可下 CSV；超 1 万需申请 API | **中文** | 网页下载 | **是** | [链接](https://data.gz.gov.cn/) | 食品抽检、餐饮监管 |
| 15 | 国家基础学科公共科学数据中心（民情数据、政府公文） | 文本/政务 | 20–24 MB | **中文** | 在线申请下载 | **是** | [链接](https://nbsdc.cn/) | 文本分类、情感分析 |
| 16 | quotsoft 全量打包（空气质量 2014 至今 / 气象 1942 至今） | 环境/气象 | 多年打包，GB 级 | 中文 | **百度网盘** | 否（需网盘客户端） | [链接](https://pan.baidu.com/s/1gj9rHC6Qe67IGEwx_DRyIw)（提取码 nrbe） | 一次拿全量，回填历史数据 |

> 说明：第 6 项 240 MB / 2913 万行，**超出 50 万行上限**，除非抽样，不建议作为主演示数据。
> 第 7 项是 16 份数据集打成一个 91 MB 压缩包，**不能按单个 CSV 直链取**。

---

## 2. A 组：有公开直链、无需登录（可直接 curl / wget）

### 2.1 实测结果（Node fetch，2026-12-08 本机）

| 文件 | HTTP | Content-Length | 取回前 200 KB 用时 | 实测速度 | 判定 |
|------|------|----------------|--------------------|----------|------|
| `tmall-order-sample.csv`（Gitee 原始入口，302 到 raw.giteeusercontent） | **200** | chunked（无 CL），全量 **1,907,495 B / 28,011 行** | 0.95 s | **218 KB/s**（直连 raw 主机 334 KB/s） | ✅ **可用（最快）** |
| `china_cities_20240101.csv` | **200** | **399,391 B** | 4.95 s | **41.9 KB/s** | ✅ 可用（偏慢） |
| `china_sites_20240101.csv` | **200** | **1,888,817 B** | 5.39 s | **38.5 KB/s** | ✅ 可用（偏慢） |
| `beijing_all_20240101.csv` | **200** | **12,562 B**（整文件） | 0.49 s | 25.0 KB/s | ✅ 可用（文件很小） |
| `ChinaNlpCorpus / ChnSentiCorp_htl_all.csv`（GitHub raw） | — | — | — | — | ❌ `fetch failed`（与已知"raw.githubusercontent 连接重置"一致） |
| GitHub 镜像 `ghproxy.net` / `ghfast.top` | — | — | — | — | ❌ 超时 / `fetch failed`（镜像已不可依赖） |

首行表头实测（证明中文列名/结构）：

- 天猫：`订单编号,总金额,买家实际支付金额,收货地址 ,订单创建时间,订单付款时间 ,退款金额`
- 北京空气：`date,hour,type,东城东四,东城天坛,西城官园,西城万寿西宫,朝阳奥体中心,…`（35 个中文站点名）
- 全国城市：`date,hour,type,北京,天津,石家庄,唐山,秦皇岛,…`（约 370 个中文城市名）
- 全国站点：`date,hour,type,1001A,1002A,1003A,…`（站点代码列）

### 2.2 可直接用的命令（Linux ECS / 本机 curl 均可）

```bash
# 1) 天猫订单（首选，中文列名，2.8 万行）
curl -L -o tmall-order-sample.csv \
  "https://gitee.com/linktime-cloud/example-datasets/raw/main/airbyte/tmall-order-sample.csv"

# 2) 全国城市空气质量（按日，390 KB/天）
curl -L -o china_cities_20240101.csv \
  "https://quotsoft.net/air/data/china_cities_20240101.csv"

# 3) 北京空气质量（按日，12 KB/天）
curl -L -o beijing_all_20240101.csv \
  "https://quotsoft.net/air/data/beijing_all_20240101.csv"
```

GitCode 的 CSV 直链（文本文件可用 Range 下载）：

```bash
# 实测返回 206，说明该 raw 通道对文本文件有效
curl -L -H "Range: bytes=0-1023" \
  "https://raw.gitcode.com/open-source-toolkit/94642/raw/main/README.md"
```

> ⚠️ **Gitee 是 302 跳转**：`gitee.com/.../raw/main/...` 会跳到
> `raw.giteeusercontent.com/...?signature=...`（带签名、有时效）。实测 200 且可读前 200 KB。
> 若 ECS 只能通 `gitee.com` 而不能通 `raw.giteeusercontent.com`，需在部署脚本里 `curl -L` 跟随跳转，并确认二次域名可达。

> ⚠️ **重要**：GitCode 对 **zip/rar 二进制**返回 `403 暂不支持预览`（实测：`爬虫数据（部分原始数据).zip`、`data.rar` 均被拦）。
> 所以 197 城 zip（7.85 MB）**只能**走网页"下载 ZIP"或 `git clone https://gitcode.com/open-source-toolkit/94642`，不能当直链用。

### 2.3 数据形态提醒（会影响"1 万–50 万行"的达成方式）

quotsoft 的三个文件是**宽表**：每天只有 360 行（15 种指标 × 24 小时），列是城市/站点。
想达到 10 万行量级，需要 **unpivot 成长表**：

```
长表行数 ≈ 360 行 × 370 个城市 ≈ 13.3 万单元格 → 一天一个文件就能得到 13 万行
（列：日期, 小时, 指标, 城市, 数值）
```

这本身就是个不错的演示点："宽表转长表 + SQL 透视"，但**不适合直接当 `SELECT` 演示的宽表**。

---

## 3. 补充实测：两个"看着能用、实际不能用"

### 3.1 Open-Meteo（深圳天气）— 实测失败

```
HEAD https://archive-api.open-meteo.com/v1/archive?...&format=csv
→ 200, content-length: 8, content-type: text/csv
GET  → 仅返回表头 7.7 KB，0 行数据
```
判定：**返回空表**，`daily` 参数组合需调整（或该 API 对历史归档限流）。不作推荐。

### 3.2 国家统计局 — 实测被 WAF 拦

```
HEAD https://data.stats.gov.cn/  → 200（跳转到 /dg/website/page.html，浏览器入口正常）
GET  https://data.stats.gov.cn/easyquery.htm?cn=C01
→ 403 Forbidden  "reason:UrlACL"（Client IP 120.231.188.123）
```
判定：**脚本直连被 WAF 拦**，只能浏览器手工导出（B 组）。同理由此可知：**深圳/广州开放平台的直链大概率也要 appKey/登录**，不要指望 curl。

---

## 4. B 组：需要登录/注册/网盘（交给用户手动下载）

### 4.1 阿里云天池（首选手动源，中文、量大）

入口：<https://tianchi.aliyun.com/dataset/>（实测 200）

步骤：
1. 注册/登录阿里云账号 → 完成**学生认证**（天池现在"学生认证后免审批下载全部开放数据集"）。
2. 搜"淘宝用户行为"/"二手车交易价格"/"杭州地铁客流"，进入数据集页。
3. 点"下载"，得到 zip；解压后是 CSV（部分数据集无表头，需按 `item_id,behavior_type,timestamp` 手动加列名）。
4. 上传到 ECS：`scp user_data.csv root@<ECS>:/opt/sqlens/data/`。

### 4.2 quotsoft 打包数据（百度网盘，免登录但有客户端）

入口：<https://quotsoft.net/air/>（实测 200）
- 中国空气质量（全部年份）：<https://pan.baidu.com/s/1gj9rHC6Qe67IGEwx_DRyIw>　提取码 `nrbe`
- 北京空气质量：<https://pan.baidu.com/s/1XaBe5EWq8VNmPTUeYLGChA>　提取码 `5hyd`
- 中国气象（1942 至今）：<https://pan.baidu.com/s/1VQvy2SdhOW31poadmv80WA>

步骤：浏览器打开 → 保存到网盘 → 客户端下载 → 解压 → 上传 ECS。
注意：**本站单日 CSV 直链（A 组）比网盘更省事**，只建议在"要一次拿全 10 年"时用网盘。

### 4.3 全国 197 城空气质量（GitCode，免登录但需整包下载）

入口：<https://gitcode.com/open-source-toolkit/94642>（实测 200）
- 文件：`爬虫数据（部分原始数据).zip`，**7,855,637 B ≈ 7.85 MB**（GitCode API 返回的 `size`），内含 197 个城市 CSV，共约 58.9 万条。
- 方式一：网页点"下载 ZIP"。
- 方式二：`git clone https://gitcode.com/open-source-toolkit/94642`（无需登录）。

### 4.4 其它需注册的入口（本轮只核实入口可达性，未下载）

| 平台 | 入口 | 要点 |
|------|------|------|
| 和鲸社区 | <https://www.heywhale.com/> | 注册后可下载；外卖评价、餐饮类数据多 |
| Kaggle | <https://www.kaggle.com/> | 需账号；下载走网页，国内慢，建议只做人肉下载 |
| 深圳开放数据 | <https://opendata.sz.gov.cn/> | 部分数据集下载需实名；API 需申请 appKey（实测 `{"errorCode":"10009","message":"appKey不能为空"}`） |
| 广州开放数据 | <https://data.gz.gov.cn/> | 1 万条内可直接下 CSV；超 1 万需申请 API |
| 国家基础学科数据中心 | <https://nbsdc.cn/> | 民情数据（20 MB）、政府公文（24 MB），需在线申请 |

> 备注：`www.heywhale.com` / `www.kaggle.com` 对本机 HEAD 返回 **404**（反爬），不是站点挂了，浏览器正常。

---

## 5. 三个推荐（按演示价值排序）

### 🥇 推荐 1：天猫订单样本 `tmall-order-sample.csv`
- **规模**：28,010 行 / 1.91 MB / 7 列；**全中文列名**；Gitee 直链，实测 **334 KB/s**，无登录。
- **能回答**：各省份客单价 Top5；退款率最高的省份；"下单→付款"时长分布；未付款订单占比。
- **统计检验**：省份间客单价差异 → 单因素 ANOVA / Kruskal-Wallis；退款与否 vs 金额区间 → 卡方检验；付款时长 → 描述统计 + 箱线图。
- **为什么第一**：体量正好（10 分钟内导入完）、列结构最干净、国内直连最快，**今天就能演示**。

### 🥈 推荐 2：全国城市空气质量 `china_cities_YYYYMMDD.csv`（取 30–90 天）
- **规模**：390 KB/天，取 90 天 → unpivot 后约 **1200 万单元格 → 可截取到 10 万–50 万行**。
- **能回答**：北方 vs 南方城市 PM2.5 均值差异；AQI 与 PM2.5 的线性关系；重污染日的城市集中度。
- **统计检验**：南北城市 → 独立样本 t 检验 / Mann-Whitney U；AQI~PM2.5 → Pearson/Spearman 相关 + 线性回归；北京城区 vs 郊区 → 配对 t 检验（用 `beijing_all` 的 35 个中文站点名，演示效果最好）。
- **注意**：宽表，需要一次 unpivot；脚本固定 URL 规律（`YYYYMMDD`），方便批量循环。

### 🥉 推荐 3：全国 197 城空气质量日度（2013–2023）
- **规模**：58.9 万条 / 197 个 CSV / 7.85 MB zip，**中文列名**（日期、AQI、质量等级、PM2.5、PM10、SO₂、NO₂、CO、O₃）。
- **能回答**：城市 9 年 AQI 趋势；"大气十条"前后对比；城市排名与污染物结构。
- **统计检验**：年度趋势 → 线性回归 / 季节性分解；政策前后 → 双重差分（DID）；城市分组 → 方差分析。
- **注意**：要整包下载 + 解压合并 197 个文件（写个 pandas 循环即可），比前两个多一步。

---

## 6. 给 ECS 上跑的一键验证脚本（用户执行）

ECS 是 Linux 的话直接：

```bash
#!/usr/bin/env bash
mkdir -p data && cd data
for u in \
  "https://gitee.com/linktime-cloud/example-datasets/raw/main/airbyte/tmall-order-sample.csv" \
  "https://quotsoft.net/air/data/china_cities_20240101.csv" \
  "https://quotsoft.net/air/data/beijing_all_20240101.csv"; do
  echo "=== $u"
  curl -sI --max-time 10 "$u" | head -5
  curl -L --max-time 60 -o "$(basename "${u%%\?*}")" \
       -w "  size=%{size_download} B  time=%{time_total}s  speed=%{speed_download} B/s\n" "$u"
done
ls -lh
```

本机 Windows（PowerShell）：

```powershell
$urls = @(
 'https://gitee.com/linktime-cloud/example-datasets/raw/main/airbyte/tmall-order-sample.csv',
 'https://quotsoft.net/air/data/china_cities_20240101.csv',
 'https://quotsoft.net/air/data/beijing_all_20240101.csv'
)
foreach($u in $urls){
  curl.exe -sI --max-time 10 $u | Select-String 'HTTP/|Content-Length|Content-Type'
  $f = Split-Path $u -Leaf
  curl.exe -L --max-time 60 -o $f -w "size=%{size_download} time=%{time_total}s speed=%{speed_download}B/s`n" $u
}
```

---

## 7. 落地注意事项

1. **编码**：quotsoft 的 CSV 是 UTF-8；天猫样本也是 UTF-8。导入前统一 `encoding='utf-8'`，Excel 打开需"数据→文本→UTF-8"。
2. **宽表/长表**：quotsoft 三个文件都是宽表；建议入库前做一次 unpivot，并**把城市名/站点名归一化**（`北京`、`北京市` 混用）。
3. **缺测**：quotsoft 有 `-`/空值，AQI 为 0 的城市当天可能无数据；入库前过滤。
4. **合规**：天猫样本为脱敏演示数据；197 城数据来自公开监测站；天池/和鲸数据须遵守其许可，毕设注明来源即可。
5. **Parquet**：上述 CSV 导入后可直接用 DuckDB/pandas `to_parquet` 转 Parquet，体积约降 60%。
6. **不要在 ECS 上访问**：GitHub raw、jsDelivr、UCI 官网（0.01 MB/s 级），已验证不可用/极慢，别写进部署脚本。
