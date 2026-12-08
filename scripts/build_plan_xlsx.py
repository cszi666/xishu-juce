# -*- coding: utf-8 -*-
"""生成《设计需求与规划表》xlsx + markdown 镜像。

左侧是达成功能所需的环境与工具，右侧是进度与功能内容，方便按状态/优先级筛选。
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
DOCS.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 样式
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
BODY_FONT = Font(name="微软雅黑", size=9.5)
BOLD_FONT = Font(name="微软雅黑", size=9.5, bold=True)
TITLE_FONT = Font(name="微软雅黑", size=14, bold=True, color="1F3864")
THIN = Side(style="thin", color="D6DCE4")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
GROUP_FILL = PatternFill("solid", fgColor="EEF2F7")

STATUS_FILL = {
    "已完成": PatternFill("solid", fgColor="D1FAE5"),
    "进行中": PatternFill("solid", fgColor="FEF3C7"),
    "未开始": PatternFill("solid", fgColor="F1F5F9"),
    "待决策": PatternFill("solid", fgColor="EDE9FE"),
}

# ---------------------------------------------------------------- 需求
REQUIREMENTS = [
    ("R1", "数据分析", "总体", "对用户提供的基础数据完成统计理解与多维分析",
     "4 类核心问法执行结果正确；答不了时明确拒绝", "70%"),
    ("R1.1", "数据分析", "数据接入", "CSV / Parquet 上传，落库 DuckDB，保留原始文件",
     "5000 行文件上传→剖析耗时 ≤ 3 s", "100%"),
    ("R1.2", "数据分析", "结构理解", "字段类型、空值率、基数、样例值、表关系",
     "8 列全部产出，样例值可读", "100%"),
    ("R1.3", "数据分析", "自然语言问数", "中文口语提问 → SQL → 执行 → 结果",
     "4 类核心问法正确率 ≥ 90%", "70%"),
    ("R1.4", "数据分析", "复杂问法", "过滤、比率、去重、时间条件、窗口计算",
     "5 类复杂问法 ≥ 80%（需真实模型 + 验证层）", "20%"),
    ("R1.5", "数据分析", "多表关联", "JOIN / 关系推断 / 口径说明",
     "2–3 表 JOIN 正确率 ≥ 60%，错误可归因", "0%"),
    ("R1.6", "数据分析", "结果可信", "不可答时拒绝；答后自检空集/量级/口径",
     "误答率 ≈ 0；每次回答带 trace", "70%"),
    ("R2", "数据可视化", "总体", "自动推荐并渲染图表，支持导出",
     "3 类图表自动切换正确率 ≥ 90%", "60%"),
    ("R2.1", "数据可视化", "图表推荐", "按结果集形状选柱/折线/饼",
     "5 行以内分类→柱，时间序列→折线", "90%"),
    ("R2.2", "数据可视化", "交互与导出", "图表联动、PNG/CSV 导出",
     "导出文件与页面数据一致", "40%"),
    ("R2.3", "数据可视化", "统计图表", "直方图+KDE、箱线图、QQ 图、置信带",
     "4 类统计图可用", "0%"),
    ("R3", "统计模拟测试", "总体", "在数据上做统计检验与模拟，给出结论与不确定性",
     "5 类检验 + 3 类模拟，与 scipy/R 结果误差 < 1e-6", "85%"),
    ("R3.1", "统计模拟测试", "描述统计", "均值/中位数/标准差/偏度峰度/分位数",
     "与 pandas.describe 完全一致", "0%"),
    ("R3.2", "统计模拟测试", "假设检验", "t 检验、方差分析、卡方、非参数检验",
     "p 值与 scipy 对标一致，输出效应量", "0%"),
    ("R3.3", "统计模拟测试", "相关与回归", "皮尔逊/斯皮尔曼、一元/多元线性回归",
     "系数与 R² 与 statsmodels 一致", "0%"),
    ("R3.4", "统计模拟测试", "Bootstrap", "重抽样置信区间（均值/中位数/比率）",
     "1000 次重抽样，置信区间覆盖率 ≥ 93%", "0%"),
    ("R3.5", "统计模拟测试", "蒙特卡洛", "按分布模拟 N 次，输出均值/区间/风险概率",
     "10 万次模拟 ≤ 5 s", "0%"),
    ("R3.6", "统计模拟测试", "A/B 实验模拟", "效应量、统计功效、最小样本量",
     "功效计算与 statsmodels 一致", "0%"),
    ("R3.7", "统计模拟测试", "结论解释", "把 p 值/区间翻译成中文结论与注意事项",
     "结论不含统计误用（如 p<0.05 即证明因果）", "0%"),
    ("R4", "非功能", "总体", "可部署、可评测、安全、可离线",
     "见各子项验收标准", "60%"),
    ("R4.1", "非功能", "可部署", "单机 + 云端（Docker/Nginx/数据卷）",
     "一条命令起服务，云端公网可访问", "15%"),
    ("R4.2", "非功能", "可评测", "固定评测集 + 执行等价 + 分组报告",
     "≥ 60 条用例，一键出报告", "60%"),
    ("R4.3", "非功能", "安全", "鉴权、限流、只读护栏、上传清理",
     "未授权请求 401；危险 SQL 拦截 100%", "80%"),
    ("R4.4", "非功能", "可离线", "断网可演示（本地规则引擎兜底）",
     "拔网线仍可完成一次完整问答", "90%"),
    ("R4.5", "非功能", "可追溯", "trace、成本、失败归因",
     "每条提问可回放，费用可核算", "60%"),
]
# ---------------------------------------------------------------- 规划（左：环境+工具；右：功能与进度）
# (编号, 环境, 工具/技术, 模块, 功能内容, 优先级, 进度, 状态, 工时天, 验收, 需求)
PLAN = [
    # A 数据接入
    ("A1", "本机 / 容器 Python 3.12", "FastAPI、python-multipart、DuckDB 2.0.1",
     "数据接入", "CSV/Parquet 上传、落库、原始文件留存", "P0", 100, "已完成", 1,
     "5000 行上传→剖析 ≤ 3 s", "R1.1"),
    ("A2", "DuckDB 2.0.1", "information_schema、DuckDB 统计函数",
     "结构理解", "字段类型/空值率/基数/样例值/表关系", "P0", 100, "已完成", 1,
     "8 列全部产出且可读", "R1.2"),
    ("A3", "pandas 3.0.2", "pandas、numpy",
     "数据质量体检", "重复行、缺失率、异常值、字段分布体检报告", "P2", 0, "未开始", 2,
     "生成一页质量报告", "R1.2"),
    # B 智能分析
    ("B1", "任意 OpenAI 兼容端点（可选 mock）", "自研编排 nl2sql.py、DeepSeek/Qwen API",
     "单表问数", "检索→生成→校验→执行→纠错→结论", "P0", 95, "进行中", 4,
     "4 类核心问法 ≥ 90%", "R1.3"),
    ("B2", "同上 + 关系推断", "表关系候选生成、JOIN 提示词",
     "多表问数", "2–3 表 JOIN 的生成与口径校验", "P2", 0, "未开始", 6,
     "JOIN 正确率 ≥ 60%", "R1.5"),
    ("B3", "同上", "sqlglot 30.38、DuckDB 窗口函数",
     "复杂问法", "过滤/比率/去重计数/时间条件/窗口计算", "P0", 60, "进行中", 5,
     "5 类复杂问法 ≥ 80%", "R1.4"),
    ("B4", "同上", "澄清对话状态机",
     "澄清机制", "缺时间范围、指代不明、口径不明时反问", "P1", 70, "进行中", 3,
     "5 类模糊问法给出澄清问题", "R1.6"),
    ("B5", "pgvector / Chroma（可选）", "两级检索：表→列、样例值召回",
     "检索增强", "按问题召回相关表与列，替代全量 schema 硬塞", "P1", 25, "进行中", 3,
     "候选表≤8 张时召回率 ≥ 90%", "R1.3"),
    ("B6", "DuckDB + scipy", "结果自检（空集/量级/口径交叉验证）",
     "验证层", "答后校验：空集、量级异常、口径交叉、二次抽样复核", "P0", 100, "已完成", 6,
     "误答率 ≈ 0", "R1.6"),
    # C 可视化
    ("C1", "浏览器", "ECharts 5（CDN 或本地化）",
     "图表推荐", "按结果形状自动选柱/折线/饼", "P0", 100, "已完成", 1,
     "3 类图表切换正确率 ≥ 90%", "R2.1"),
    ("C2", "浏览器 + 后端", "ECharts、CSV 导出、PNG 导出",
     "交互与导出", "图例/提示/缩放、CSV 与图片导出", "P0", 95, "进行中", 3,
     "导出内容与页面一致", "R2.2"),
    ("C3", "浏览器", "ECharts 直方图/箱线/散点、matplotlib（服务端出图）",
     "统计图表", "直方图+KDE、箱线图、QQ 图、置信带", "P0", 90, "进行中", 4,
     "4 类统计图可用", "R2.3"),
    ("C4", "浏览器", "前端断言 + 截图比对",
     "图表校验", "图表数据点与查询结果一致性校验", "P2", 0, "未开始", 2,
     "抽样 20 次零不一致", "R2.2"),
    # D 统计模拟
    ("D1", "scipy 1.17.1 / pandas 3.0.2", "pandas.describe、scipy.stats",
     "描述统计", "集中趋势、离散程度、偏度峰度、分位数", "P0", 100, "已完成", 2,
     "与 pandas 结果完全一致", "R3.1"),
    ("D2", "scipy 1.17.1", "scipy.stats（ttest/ANOVA/chi2/mannwhitney）",
     "假设检验", "t 检验、方差分析、卡方、非参数检验 + 效应量", "P0", 100, "已完成", 5,
     "p 值与 scipy 一致，输出效应量", "R3.2"),
    ("D3", "statsmodels 0.14.6", "statsmodels.api、OLS",
     "相关与回归", "相关系数、一元/多元回归、残差诊断", "P0", 100, "已完成", 3,
     "系数/R² 与 statsmodels 一致", "R3.3"),
    ("D4", "numpy 2.0.1", "numpy.random、自写 bootstrap",
     "Bootstrap", "均值/中位数/比率的重抽样置信区间", "P1", 100, "已完成", 2,
     "1000 次重抽样覆盖度 ≥ 93%", "R3.4"),
    ("D5", "numpy 2.0.1", "numpy 向量化、蒙特卡洛",
     "蒙特卡洛模拟", "按分布模拟 N 次，输出分布、区间、风险概率", "P1", 100, "已完成", 3,
     "10 万次 ≤ 5 s", "R3.5"),
    ("D6", "statsmodels 0.14.6", "statsmodels.stats.power",
     "A/B 实验模拟", "效应量、统计功效、最小样本量", "P2", 100, "已完成", 3,
     "功效与 statsmodels 一致", "R3.6"),
    ("D7", "scipy + ECharts", "结论模板 + 统计图表",
     "结论解释", "把 p 值/区间翻译成中文结论与使用限制", "P0", 90, "进行中", 3,
     "不出现“p<0.05 即因果”类误用", "R3.7"),
    # E 质量保障
    ("E1", "pytest 8.4.2", "自研评测器、执行等价比对",
     "评测框架", "准确率、分组指标、失败归因", "P0", 80, "进行中", 1,
     "16 条用例稳定复现", "R4.2"),
    ("E2", "pytest", "中文问题集、BIRD/Spider 子集",
     "评测集扩充", "扩到 60–100 条，覆盖 5 类问法", "P0", 25, "进行中", 4,
     "60 条用例一键出报告", "R4.2"),
    ("E3", "pytest", "配置化 A/B",
     "消融实验", "有无检索、有无自纠错、有无验证层三组对照", "P1", 0, "未开始", 3,
     "三组对照表可导出", "R4.2"),
    ("E4", "pytest + Promptfoo（可选）", "红队用例集",
     "红队测试", "提示注入、越权取数、诱导写操作", "P2", 0, "未开始", 2,
     "20 条攻击全部拒绝", "R4.3"),
    # F 工程与部署
    ("F1", "DuckDB", "sqlglot AST 校验、白名单、限额",
     "只读护栏", "单语句、表白名单、函数白名单、禁文件函数、行数上限", "P0", 95, "已完成", 1,
     "9 类危险语句 100% 拦截", "R4.3"),
    ("F2", "MySQL 8.0.44", "pymysql 2.2.8、双后端存储",
     "元数据存储", "数据源/轨迹/评测落库，Navicat 可查", "P0", 100, "已完成", 1,
     "服务重启后数据不丢", "R4.5"),
    ("F3", "MySQL + 可选 Langfuse Cloud", "trace 自研、成本核算",
     "可观测", "每步耗时、token、费用、失败原因", "P1", 60, "进行中", 2,
     "每条提问可回放", "R4.5"),
    ("F4", "任意服务器", "Bearer Token 中间件 / Nginx Basic Auth",
     "鉴权限流", "接口鉴权、单 IP 限流、上传大小限制", "P0", 100, "已完成", 2,
     "未授权请求 401", "R4.3"),
    ("F5", "Linux 云主机（2C4G）", "Docker、Nginx、数据卷",
     "云端部署", "镜像构建、反代（SSE 不缓冲）、数据卷、健康检查", "P0", 95, "进行中", 3,
     "公网可访问，重启不丢数据", "R4.1"),
    ("F6", "本机", "内置规则引擎（mock）",
     "离线兜底", "断网时仍可完整演示一次问答", "P0", 90, "已完成", 1,
     "拔网线可演示", "R4.4"),
]

ENV_ROWS = [
    ("Python", "3.12.13（conda torch_gpu）", "运行时", "已具备", "已有环境，venv 继承", "路径 D:\\Anaconda3\\envs\\torch_gpu"),
    ("FastAPI", "0.135.3", "接口与 SSE", "已具备", "torch_gpu 自带", "—"),
    ("uvicorn", "0.44.0", "ASGI 服务", "已具备", "torch_gpu 自带", "单 worker（DuckDB 单进程写）"),
    ("DuckDB", "2.0.1", "分析引擎", "已具备", "wheel 解压安装", "本机离线安装"),
    ("sqlglot", "30.38.0", "SQL 解析与护栏", "已具备", "wheel 解压安装", "—"),
    ("pymysql", "2.2.8", "MySQL 客户端", "已具备", "wheel 解压安装", "—"),
    ("MySQL Server", "8.0.44", "元数据库", "已具备", "系统已装，需手动启动服务", "net start MySQL80"),
    ("numpy", "2.0.1", "数值计算", "已具备", "torch_gpu 自带", "统计模拟依赖"),
    ("pandas", "3.0.2", "数据处理", "已具备", "torch_gpu 自带", "—"),
    ("scipy", "1.17.1", "统计检验", "已具备", "torch_gpu 自带", "统计模拟核心依赖"),
    ("statsmodels", "0.14.6", "回归/功效分析", "已具备", "torch_gpu 自带", "—"),
    ("matplotlib / seaborn", "3.10.8 / 0.13.2", "服务端出图", "已具备", "torch_gpu 自带", "QQ 图/置信带"),
    ("ECharts", "5.x（CDN）", "前端可视化", "已具备", "CDN 引入", "建议上云前本地化，避免断网失效"),
    ("pytest", "8.4.2", "测试与评测", "已具备", "torch_gpu 自带", "35 项通过"),
    ("Node.js", "22.19.0", "前端/Promptfoo", "已具备", "系统已装", "Promptfoo 需 Node"),
    ("Docker", "—", "云端部署", "本机缺", "云端服务器安装", "本机 16 GB 不装亦可"),
    ("Nginx", "—", "反向代理", "本机缺", "云端服务器安装", "SSE 需关闭缓冲"),
    ("Langfuse", "—", "链路追踪（可选）", "未接入", "Cloud 免费层", "自建需 7 容器，不推荐"),
]


def style_header(ws, row: int, ncols: int, height: int = 30) -> None:
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = height


def write_sheet(ws, title: str, headers: list[str], rows: list[tuple], widths: list[int],
                freeze: str = "C2", wrap_cols: tuple[int, ...] = ()) -> None:
    ws.sheet_view.showGridLines = False
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    ws.row_dimensions[1].height = 26

    for i, h in enumerate(headers, start=1):
        ws.cell(row=2, column=i, value=h)
    style_header(ws, 2, len(headers))

    for r, row in enumerate(rows, start=3):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(
                vertical="center",
                wrap_text=(c in wrap_cols),
                horizontal="center" if c != 5 else "left",
            )

    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A2:{get_column_letter(len(headers))}{len(rows) + 2}"


def main() -> None:
    wb = Workbook()

    # ---------------- 1 说明
    ws = wb.active
    ws.title = "说明"
    ws.sheet_view.showGridLines = False
    ws["A1"] = "析数俱测 · 设计需求与规划表"
    ws["A1"].font = Font(name="微软雅黑", size=16, bold=True, color="1F3864")
    ws.merge_cells("A1:F1")
    lines = [
        ("版本", "v1.0（2026-12-08）"),
        ("适用范围", "毕业设计；只保留能在 12 周内交付并验收的功能"),
        ("读法·左半", "「所需环境」「所需工具/技术」= 达成该功能要准备什么"),
        ("读法·右半", "「功能内容」「优先级」「当前进度」「状态」「工时」「验收」= 做到什么程度"),
        ("筛选", "第 2 行已开启自动筛选：可按状态、优先级、模块快速过滤"),
        ("进度口径", "百分比 = 该功能在当前代码库中的完成度，依据是实测结果，不是计划值"),
        ("工时口径", "单位为人日（≈ 6 小时），按“熟练但首次实现”估，含调试"),
        ("图例", "已完成=绿；进行中=黄；未开始=灰；待决策=紫"),
        ("关键结论", "统计模拟（D 组）依赖已全部具备，是投入产出比最高的模块；"
                     "验证层 B6 与鉴权 F4 是当前最大风险"),
    ]
    for i, (k, v) in enumerate(lines, start=3):
        ws.cell(row=i, column=1, value=k).font = BOLD_FONT
        cell = ws.cell(row=i, column=2, value=v)
        cell.font = BODY_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=6)
        ws.row_dimensions[i].height = 32
    ws.column_dimensions["A"].width = 14
    for col in "BCDEF":
        ws.column_dimensions[col].width = 22

    # ---------------- 2 设计需求
    ws = wb.create_sheet("设计需求")
    write_sheet(
        ws, "一、设计需求（R1–R4）",
        ["编号", "需求", "子需求", "说明", "验收标准", "当前达成"],
        [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in REQUIREMENTS],
        widths=[8, 16, 16, 40, 40, 10],
        freeze="B3",
        wrap_cols=(4, 5),
    )

    # ---------------- 3 设计规划
    ws = wb.create_sheet("设计规划")
    write_sheet(
        ws, "二、设计规划（左：环境与工具 / 右：功能与进度）",
        ["编号", "所需环境", "所需工具 / 技术", "功能模块", "功能内容",
         "优先级", "当前进度", "状态", "工时(人日)", "验收标准", "对应需求"],
        PLAN,
        widths=[7, 22, 30, 14, 40, 8, 9, 9, 10, 34, 9],
        freeze="C3",
        wrap_cols=(2, 3, 5, 10),
    )
    # 状态底色 + 进度数据条
    for r in range(3, len(PLAN) + 3):
        status = ws.cell(row=r, column=8).value
        if status in STATUS_FILL:
            ws.cell(row=r, column=8).fill = STATUS_FILL[status]
        ws.cell(row=r, column=7).number_format = "0"
    ws.conditional_formatting.add(
        f"G3:G{len(PLAN) + 2}",
        DataBarRule(start_type="num", start_value=0, end_type="num", end_value=100,
                    color="1D4ED8", showValue=True),
    )

    # ---------------- 4 环境清单
    ws = wb.create_sheet("环境清单")
    write_sheet(
        ws, "三、环境与工具清单（本机实测）",
        ["工具", "版本", "用途", "是否具备", "获取方式", "备注"],
        ENV_ROWS,
        widths=[18, 22, 18, 10, 24, 34],
        freeze="A3",
        wrap_cols=(5, 6),
    )

    # ---------------- 5 进度汇总
    ws = wb.create_sheet("进度汇总")
    ws.sheet_view.showGridLines = False
    ws["A1"] = "四、进度汇总（公式自动计算）"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:F1")
    headers = ["模块", "条目数", "P0 工时(人日)", "P1 工时", "P2 工时", "已完成条目"]
    for i, h in enumerate(headers, start=1):
        ws.cell(row=2, column=i, value=h)
    style_header(ws, 2, len(headers), 26)

    modules = sorted({p[3] for p in PLAN})
    plan_rows = len(PLAN) + 2
    for r, mod in enumerate(modules, start=3):
        ws.cell(row=r, column=1, value=mod).font = BODY_FONT
        ws.cell(row=r, column=2,
                value=f'=COUNTIF(设计规划!$D$3:$D${plan_rows},"{mod}")')
        ws.cell(row=r, column=3,
                value=f'=SUMIFS(设计规划!$I$3:$I${plan_rows},设计规划!$D$3:$D${plan_rows},"{mod}",'
                      f'设计规划!$F$3:$F${plan_rows},"P0")')
        ws.cell(row=r, column=4,
                value=f'=SUMIFS(设计规划!$I$3:$I${plan_rows},设计规划!$D$3:$D${plan_rows},"{mod}",'
                      f'设计规划!$F$3:$F${plan_rows},"P1")')
        ws.cell(row=r, column=5,
                value=f'=SUMIFS(设计规划!$I$3:$I${plan_rows},设计规划!$D$3:$D${plan_rows},"{mod}",'
                      f'设计规划!$F$3:$F${plan_rows},"P2")')
        ws.cell(row=r, column=6,
                value=f'=COUNTIFS(设计规划!$D$3:$D${plan_rows},"{mod}",'
                      f'设计规划!$H$3:$H${plan_rows},"已完成")')
        for c in range(1, 7):
            cell = ws.cell(row=r, column=c)
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center" if c > 1 else "left")

    total_row = 3 + len(modules)
    ws.cell(row=total_row, column=1, value="合计").font = BOLD_FONT
    for c in range(2, 7):
        col = get_column_letter(c)
        ws.cell(row=total_row, column=c,
                value=f"=SUM({col}3:{col}{total_row - 1})").font = BOLD_FONT
        ws.cell(row=total_row, column=c).border = BORDER
        ws.cell(row=total_row, column=c).alignment = Alignment(horizontal="center")
    ws.cell(row=total_row, column=1).border = BORDER

    note = ws.cell(row=total_row + 2, column=1,
                   value="说明：P0 = 12 周内必须交付；P1 = 有余力再做；P2 = 答辩后可延展项。")
    note.font = Font(name="微软雅黑", size=9, italic=True, color="64748B")

    for i, w in enumerate([16, 10, 14, 12, 12, 14], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    out = DOCS / "设计需求与规划表.xlsx"
    wb.save(out)
    print(f"saved: {out} ({out.stat().st_size // 1024} KB)")

    # ---------------- markdown 镜像
    def md_table(headers: list[str], rows: list[tuple]) -> str:
        head = "| " + " | ".join(headers) + " |"
        sep = "|" + "|".join(["---"] * len(headers)) + "|"
        body = "\n".join("| " + " | ".join(str(v) for v in row) + " |" for row in rows)
        return f"{head}\n{sep}\n{body}"

    md = ["# 析数俱测 · 设计需求与规划（v1.0）", "",
          "> 完整可筛选版本见 `docs/设计需求与规划表.xlsx`；本文件是纯文本镜像，便于版本对比。",
          "", "## 一、设计需求", "",
          md_table(["编号", "需求", "子需求", "说明", "验收标准", "当前达成"],
                   [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in REQUIREMENTS]),
          "", "## 二、设计规划", "",
          md_table(["编号", "所需环境", "所需工具", "模块", "功能内容", "优先级", "进度", "状态", "工时", "验收标准", "需求"],
                   [(p[0], p[1], p[2], p[3], p[4], p[5], f"{p[6]}%", p[7], p[8], p[9], p[10]) for p in PLAN]),
          "", "## 三、环境清单", "",
          md_table(["工具", "版本", "用途", "是否具备", "获取方式", "备注"], ENV_ROWS),
          ""]
    (DOCS / "design-plan.md").write_text("\n".join(md), encoding="utf-8")
    print(f"saved: {DOCS / 'design-plan.md'}")


if __name__ == "__main__":
    main()
