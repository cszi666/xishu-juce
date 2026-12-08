# -*- coding: utf-8 -*-
"""生成手动功能测试用的 CSV（只放工作区，不进项目数据库）。

    python scripts/make_testdata.py

产出到 data/testcases/，并写一份 README 说明每个文件的测试点。
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "testcases"

REGIONS = ["华东", "华南", "华北", "西南", "华中", "东北"]
CHANNELS = ["线上直营", "线下门店", "分销", "直播"]
CATS = ["家用电器", "数码配件", "个护清洁", "食品饮料", "家居日用"]


def write_csv(name: str, header: list[str], rows: list[list]) -> None:
    path = OUT / name
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"  {name}: {len(rows)} 行 {len(header)} 列")


def t1_clean(n: int = 300) -> None:
    rnd = random.Random(1001)
    rows = []
    for i in range(n):
        d = date(2025, 1, 1) + timedelta(days=rnd.randint(0, 365))
        rows.append([f"SO{i:05d}", d.isoformat(), rnd.choice(REGIONS), rnd.choice(CHANNELS),
                     rnd.choice(CATS), rnd.randint(1, 9), round(rnd.uniform(20, 800), 2)])
    write_csv("t1_clean_small.csv",
              ["订单号", "下单日期", "区域", "渠道", "品类", "数量", "金额"], rows)


def t2_missing(n: int = 600) -> None:
    rnd = random.Random(1002)
    rows = []
    for i in range(n):
        amount = "" if rnd.random() < 0.12 else round(rnd.uniform(20, 800), 2)
        city = "" if rnd.random() < 0.08 else rnd.choice(["北京", "上海", "广州", "深圳", "杭州"])
        rows.append([f"SO{i:05d}", (date(2025, 3, 1) + timedelta(days=rnd.randint(0, 90))).isoformat(),
                     rnd.choice(REGIONS), city, amount])
    write_csv("t2_missing_values.csv", ["订单号", "下单日期", "区域", "城市", "金额"], rows)


def t3_messy() -> None:
    rows = [
        ["SO0001", "2025/1/3", "华东", " 1,200.50 ", "线上直营"],
        ["SO0002", "2025-01-03", "华东", "980", "线上直营"],
        ["SO0002", "2025-01-03", "华东", "980", "线上直营"],     # 重复行
        ["SO0003", "2025年1月5日", "华南 ", "N/A", "线下门店"],    # 非法日期 + 非法金额
        ["SO0004", "2025-01-05", "华南", "-300", "线下门店"],      # 负数
        ["SO0005", "2025-01-06", "华北", "0", "直播"],
        ["SO0006", "", "华北", "150.00", "直播"],                 # 空日期
        ["SO0007", "2025-01-07", "西南", "99999999", "分销"],      # 异常大
        ["SO0008", "2025-01-07", "西南", "88.8", "分销"],
        ["SO0009", "2025-01-08", "华中", "66", "线上直营"],
    ]
    write_csv("t3_messy_types.csv", ["订单号", "下单日期", "区域", "金额(元)", "渠道"], rows)


def t4_wide() -> None:
    rnd = random.Random(1004)
    header = ["记录ID"] + [f"指标{i:02d}" for i in range(1, 25)]
    rows = [[f"R{i:03d}"] + [round(rnd.uniform(0, 100), 2) for _ in range(24)] for i in range(40)]
    write_csv("t4_wide_table.csv", header, rows)


def t5_dates(n: int = 2000) -> None:
    rnd = random.Random(1005)
    start = date(2024, 1, 1)
    rows = []
    for i in range(n):
        d = start + timedelta(days=i % 730)
        rows.append([f"EV{i:05d}", d.isoformat(), f"{d.year}-{d.month:02d}",
                     rnd.choice(REGIONS), round(rnd.uniform(10, 500), 2)])
    write_csv("t5_dates.csv", ["事件号", "日期", "月份", "区域", "数值"], rows)


def t6_large(n: int = 50000) -> None:
    rnd = random.Random(1006)
    rows = []
    for i in range(n):
        d = date(2025, 1, 1) + timedelta(days=i % 365)
        rows.append([f"LW{i:06d}", d.isoformat(), rnd.choice(REGIONS), rnd.choice(CHANNELS),
                     rnd.choice(CATS), rnd.randint(1, 5), round(rnd.uniform(5, 2000), 2)])
    write_csv("t6_large_50k.csv",
              ["订单号", "下单日期", "区域", "渠道", "品类", "数量", "金额"], rows)


def t7_headers() -> None:
    rnd = random.Random(1007)
    rows = []
    for i in range(120):
        rows.append([f"U{i:04d}", rnd.choice(["男", "女"]), rnd.randint(18, 60),
                     round(rnd.uniform(0, 1), 2), round(rnd.uniform(100, 9000), 2),
                     round(rnd.uniform(1, 5), 1), rnd.choice(["是", "否"])])
    write_csv("t7_chinese_headers.csv",
              ["用户 ID", "性别", "年龄（岁）", "活跃度", "月消费（元）", "评分 (1-5)", "是否复购"], rows)


def t8_edge() -> None:
    write_csv("t8_single_row.csv", ["名称", "数值", "备注"], [["唯一记录", 42, "只有一行"]])
    write_csv("t9_weird_values.csv",
              ["编号", "文本", "数值"],
              [[1, "带,逗号的值", 0.1], [2, '带"引号"的值', -0.0],
               [3, "emoji 🚀 测试", 1e12], [4, "换行\n值", 3.14]])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print("生成测试数据：")
    t1_clean()
    t2_missing()
    t3_messy()
    t4_wide()
    t5_dates()
    t6_large()
    t7_headers()
    t8_edge()
    print(f"\n输出目录：{OUT}")


if __name__ == "__main__":
    main()
