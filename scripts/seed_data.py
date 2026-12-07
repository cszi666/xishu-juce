# -*- coding: utf-8 -*-
"""生成演示数据：一份中文表头的销售明细（CSV），外加一份课程选课数据。

    python scripts/seed_data.py

生成结果放在 data/demo/ 下，可以直接在页面上拖进去。
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "demo"

REGIONS = ["华东", "华南", "华北", "西南", "华中"]
CHANNELS = ["线上直营", "线下门店", "分销", "直播", "社群"]
CATEGORIES = ["家用电器", "数码配件", "个护清洁", "食品饮料", "家居日用"]
COURSES = ["数据结构", "操作系统", "数据库原理", "计算机网络", "软件工程", "人工智能导论", "编译原理"]
GRADES = ["大一", "大二", "大三", "大四"]


def sales_rows(n: int = 5000) -> list[list]:
    rnd = random.Random(20261207)
    start = date(2025, 1, 1)
    rows = []
    for i in range(1, n + 1):
        d = start + timedelta(days=rnd.randint(0, 540))
        qty = rnd.choice([1, 1, 1, 2, 2, 3, 5, 8])
        price = round(rnd.uniform(29, 899), 2)
        amount = round(qty * price, 2)
        rows.append([f"SO{i:06d}", d.isoformat(), rnd.choice(REGIONS), rnd.choice(CHANNELS),
                     rnd.choice(CATEGORIES), qty, amount, f"C{rnd.randint(1000, 3200)}"])
    return rows


def course_rows(n: int = 1200) -> list[list]:
    rnd = random.Random(7)
    rows = []
    for i in range(1, n + 1):
        course = rnd.choice(COURSES)
        grade = rnd.choice(GRADES)
        selected = rnd.random() > 0.18
        rows.append([f"ST{i:05d}", course, grade, "是" if selected else "否",
                     round(rnd.uniform(55, 100), 1), rnd.randint(1, 4)])
    return rows


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"wrote {path} ({len(rows)} rows)")


if __name__ == "__main__":
    write_csv(OUT / "sales.csv",
              ["订单号", "下单日期", "区域", "渠道", "品类", "数量", "金额", "客户编号"],
              sales_rows())
    write_csv(OUT / "courses.csv",
              ["学号", "课程", "年级", "是否选课", "成绩", "学分"],
              course_rows())
