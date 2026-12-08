# -*- coding: utf-8 -*-
"""构建评测集：每条 gold SQL 都会实际执行 + 过护栏，执行不通过的不写进文件。

    python scripts/build_evalset.py

输出：evalsets/demo_evalset.jsonl（覆盖 tmall / sales / courses 三套数据）
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import duckdb

from app.duck import ingest, resolve_db_path
from app.guard import validate

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evalsets" / "demo_evalset.jsonl"
WORK = ROOT / ".testdata" / "evaldb"

TMALL = "tmall"
SALES = "sales"
COURSES = "courses"

# (问题, gold SQL, 分组, 数据集)
CASES: list[tuple[str, str, str, str]] = [
    # ---------------- 天猫订单（tmall） ----------------
    ("一共有多少条订单", 'SELECT COUNT(*) FROM tmall', "单表聚合", TMALL),
    ("一共有多少个不同的收货地址", 'SELECT COUNT(DISTINCT "收货地址") FROM tmall', "去重计数", TMALL),
    ("各收货地址的订单数量", 'SELECT "收货地址", COUNT(*) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", TMALL),
    ("各收货地址的总金额", 'SELECT "收货地址", ROUND(SUM("总金额"), 2) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", TMALL),
    ("平均每笔订单的金额", 'SELECT ROUND(AVG("总金额"), 2) FROM tmall', "单表聚合", TMALL),
    ("订单总金额是多少", 'SELECT ROUND(SUM("总金额"), 2) FROM tmall', "单表聚合", TMALL),
    ("各收货地址的平均订单金额", 'SELECT "收货地址", ROUND(AVG("总金额"), 2) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", TMALL),
    ("总金额最高的前 5 个收货地址", 'SELECT "收货地址", ROUND(SUM("总金额"), 2) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 5', "排名", TMALL),
    ("订单数最少的 3 个收货地址", 'SELECT "收货地址", COUNT(*) AS c FROM tmall GROUP BY 1 ORDER BY 2 ASC LIMIT 3', "排名", TMALL),
    ("退款金额合计是多少", 'SELECT ROUND(SUM("退款金额"), 2) FROM tmall', "单表聚合", TMALL),
    ("发生过退款的订单有多少笔", 'SELECT COUNT(*) FROM tmall WHERE "退款金额" > 0', "条件过滤", TMALL),
    ("退款订单占比是多少", 'SELECT ROUND(COUNT(*) FILTER (WHERE "退款金额" > 0) * 100.0 / COUNT(*), 2) FROM tmall', "比率计算", TMALL),
    ("各收货地址的退款金额", 'SELECT "收货地址", ROUND(SUM("退款金额"), 2) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", TMALL),
    ("没有付款时间的订单有多少", 'SELECT COUNT(*) FROM tmall WHERE "订单付款时间" IS NULL', "条件过滤", TMALL),
    ("未付款订单的占比", 'SELECT ROUND(COUNT(*) FILTER (WHERE "订单付款时间" IS NULL) * 100.0 / COUNT(*), 2) FROM tmall', "比率计算", TMALL),
    ("每天的订单数量", 'SELECT CAST("订单创建时间" AS DATE) AS d, COUNT(*) FROM tmall GROUP BY 1 ORDER BY 1 LIMIT 60', "时间序列", TMALL),
    ("每天的平均订单金额", 'SELECT CAST("订单创建时间" AS DATE) AS d, ROUND(AVG("总金额"), 2) FROM tmall GROUP BY 1 ORDER BY 1 LIMIT 60', "时间序列", TMALL),
    ("订单创建时间最早和最晚分别是哪天", 'SELECT MIN("订单创建时间"), MAX("订单创建时间") FROM tmall', "单表聚合", TMALL),
    ("单笔订单的最高金额", 'SELECT ROUND(MAX("总金额"), 2) FROM tmall', "单表聚合", TMALL),
    ("单笔订单的最低金额", 'SELECT ROUND(MIN("总金额"), 2) FROM tmall', "单表聚合", TMALL),
    ("总金额在 1000 元以上的订单有多少", 'SELECT COUNT(*) FROM tmall WHERE "总金额" > 1000', "条件过滤", TMALL),
    ("总金额大于平均值的订单有多少", 'SELECT COUNT(*) FROM tmall WHERE "总金额" > (SELECT AVG("总金额") FROM tmall)', "子查询", TMALL),
    ("北京地区的订单数和总金额", 'SELECT COUNT(*), ROUND(SUM("总金额"), 2) FROM tmall WHERE "收货地址" = \'北京\'', "条件过滤", TMALL),
    ("各收货地址的客单价排名前 3", 'SELECT "收货地址", ROUND(AVG("总金额"), 2) AS a FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 3', "排名", TMALL),
    ("2 月 15 日的订单数量", 'SELECT COUNT(*) FROM tmall WHERE CAST("订单创建时间" AS DATE) = DATE \'2020-02-15\'', "时间过滤", TMALL),
    ("2 月 20 日到 2 月 25 日的总金额", 'SELECT ROUND(SUM("总金额"), 2) FROM tmall WHERE CAST("订单创建时间" AS DATE) BETWEEN DATE \'2020-02-20\' AND DATE \'2020-02-25\'', "时间过滤", TMALL),
    ("订单总金额的中位数", 'SELECT ROUND(MEDIAN("总金额"), 2) FROM tmall', "分位数", TMALL),
    ("订单总金额的 95 分位数", 'SELECT ROUND(QUANTILE_CONT("总金额", 0.95), 2) FROM tmall', "分位数", TMALL),
    ("实付金额与总金额的差额合计", 'SELECT ROUND(SUM("总金额" - "买家实际支付金额"), 2) FROM tmall', "派生指标", TMALL),
    ("各收货地址的订单数占比", 'SELECT "收货地址", ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM tmall), 2) FROM tmall GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "比率计算", TMALL),

    # ---------------- 演示销售数据（sales） ----------------
    ("一共有多少条订单记录", 'SELECT COUNT(*) FROM sales', "单表聚合", SALES),
    ("按区域统计销售金额", 'SELECT 区域, ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("各渠道的订单数量", 'SELECT 渠道, COUNT(*) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("各品类的销售金额", 'SELECT 品类, ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("平均每笔订单的金额是多少", 'SELECT ROUND(AVG(CAST(金额 AS DOUBLE)), 2) FROM sales', "单表聚合", SALES),
    ("各区域的平均订单金额", 'SELECT 区域, ROUND(AVG(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("不同区域的订单数量分布", 'SELECT 区域, COUNT(*) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("各品类的数量合计", 'SELECT 品类, ROUND(SUM(CAST(数量 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("销售金额最高的区域是哪些", 'SELECT 区域, ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 10', "排名", SALES),
    ("每月销售金额的变化趋势", "SELECT DATE_TRUNC('month', CAST(下单日期 AS TIMESTAMP)) AS m, ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 1 LIMIT 60", "时间序列", SALES),
    ("各区域的销售额占比是多少", 'SELECT 区域, ROUND(SUM(CAST(金额 AS DOUBLE)) * 100.0 / (SELECT SUM(CAST(金额 AS DOUBLE)) FROM sales), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "比率计算", SALES),
    ("只统计线上直营渠道的销售金额", 'SELECT ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales WHERE 渠道 = \'线上直营\'', "条件过滤", SALES),
    ("每天的下单数量", 'SELECT CAST(下单日期 AS DATE) AS d, COUNT(*) FROM sales GROUP BY 1 ORDER BY 1 LIMIT 120', "时间序列", SALES),
    ("订单金额的中位数", 'SELECT ROUND(MEDIAN(CAST(金额 AS DOUBLE)), 2) FROM sales', "分位数", SALES),
    ("金额最高的 10 笔订单", 'SELECT 订单号, ROUND(CAST(金额 AS DOUBLE), 2) FROM sales ORDER BY 2 DESC LIMIT 10', "排名", SALES),
    ("各区域的客户数", 'SELECT 区域, COUNT(DISTINCT 客户编号) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "去重计数", SALES),
    ("2025 年 6 月的订单数量", "SELECT COUNT(*) FROM sales WHERE DATE_TRUNC('month', CAST(下单日期 AS TIMESTAMP)) = DATE '2025-06-01'", "时间过滤", SALES),
    ("每个客户的平均消费金额", 'SELECT 客户编号, ROUND(AVG(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("各渠道的销售金额", 'SELECT 渠道, ROUND(SUM(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),
    ("销售金额超过 1000 的订单有多少", 'SELECT COUNT(*) FROM sales WHERE CAST(金额 AS DOUBLE) > 1000', "条件过滤", SALES),
    ("数量最多的前 3 个品类", 'SELECT 品类, ROUND(SUM(CAST(数量 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 3', "排名", SALES),
    ("各区域的订单金额总和与平均值", 'SELECT 区域, ROUND(SUM(CAST(金额 AS DOUBLE)), 2), ROUND(AVG(CAST(金额 AS DOUBLE)), 2) FROM sales GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", SALES),

    # ---------------- 选课数据（courses） ----------------
    ("这张表一共有多少条记录", 'SELECT COUNT(*) FROM courses', "单表聚合", COURSES),
    ("各年级实际选课的人数", 'SELECT 年级, COUNT(DISTINCT 学号) FROM courses WHERE 是否选课 = \'是\' GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", COURSES),
    ("各课程的平均成绩是多少", 'SELECT 课程, ROUND(AVG(CAST(成绩 AS DOUBLE)), 2) FROM courses GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", COURSES),
    ("平均成绩是多少", 'SELECT ROUND(AVG(CAST(成绩 AS DOUBLE)), 2) FROM courses', "单表聚合", COURSES),
    ("平均学分是多少", 'SELECT ROUND(AVG(CAST(学分 AS DOUBLE)), 2) FROM courses', "单表聚合", COURSES),
    ("实际选课的人数有多少", 'SELECT COUNT(*) FROM courses WHERE 是否选课 = \'是\'', "条件过滤", COURSES),
    ("各年级的平均学分", 'SELECT 年级, ROUND(AVG(CAST(学分 AS DOUBLE)), 2) FROM courses GROUP BY 1 ORDER BY 2 DESC LIMIT 50', "分组聚合", COURSES),
    ("成绩最高的 5 个课程及分数", 'SELECT 课程, CAST(成绩 AS DOUBLE) FROM courses ORDER BY 2 DESC LIMIT 5', "排名", COURSES),
]


def prepare() -> dict[str, str]:
    """把三份数据分别灌进独立的 DuckDB，返回 {数据集: db 路径}。"""
    WORK.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}

    # tmall：文件名决定表名，必须叫 tmall.csv
    src = ROOT / "data" / "testcases" / "tmall-order-sample.csv"
    dst = WORK / "tmall.csv"
    shutil.copy(src, dst)
    paths[TMALL], _ = ingest("tmall.csv", dst.read_bytes())

    for name in ("sales", "courses"):
        csv_path = ROOT / "data" / "demo" / f"{name}.csv"
        if not csv_path.exists():
            continue
        paths[name], _ = ingest(f"{name}.csv", csv_path.read_bytes())
    return paths


def main() -> None:
    paths = prepare()
    tables = {TMALL: ["tmall"], SALES: ["sales"], COURSES: ["courses"]}

    kept, dropped = [], []
    for question, gold, group, dataset in CASES:
        db = paths.get(dataset)
        if not db:
            dropped.append((question, f"数据集 {dataset} 缺失"))
            continue
        check = validate(gold, tables[dataset])
        if not check["ok"]:
            dropped.append((question, f"护栏拒绝：{check['reason']}"))
            continue
        try:
            conn = duckdb.connect(str(resolve_db_path(db)), read_only=True)
            rows = conn.execute(check["sql"]).fetchall()
            conn.close()
        except Exception as exc:  # noqa: BLE001
            dropped.append((question, f"执行失败：{str(exc)[:120]}"))
            continue
        kept.append({"question": question, "gold_sql": gold, "group": group, "dataset": dataset})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in kept) + "\n",
                   encoding="utf-8")

    by_ds: dict[str, int] = {}
    for c in kept:
        by_ds[c["dataset"]] = by_ds.get(c["dataset"], 0) + 1

    print(f"写入 {len(kept)} 条 -> {OUT}")
    print("按数据集：", by_ds)
    if dropped:
        print(f"\n丢弃 {len(dropped)} 条：")
        for q, why in dropped:
            print(f"  - {q}: {why}")


if __name__ == "__main__":
    main()
