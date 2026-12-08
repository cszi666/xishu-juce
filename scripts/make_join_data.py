# -*- coding: utf-8 -*-
"""生成一对可关联的测试数据（订单表 + 客户表），用于验证多表 JOIN。"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "testcases"

rnd = random.Random(2026)
CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "西安"]
LEVELS = ["普通", "银卡", "金卡"]

customers = []
for i in range(1, 41):
    customers.append([f"C{i:03d}", rnd.choice(CITIES), rnd.choices(LEVELS, weights=[6, 3, 1])[0]])

orders = []
start = date(2025, 1, 1)
for i in range(1, 201):
    cid = f"C{rnd.randint(1, 40):03d}"
    orders.append([f"SO{i:04d}", cid, (start + timedelta(days=rnd.randint(0, 120))).isoformat(),
                   round(rnd.uniform(50, 2000), 2)])

with (OUT / "t10_orders.csv").open("w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(["订单号", "客户号", "下单日期", "金额"]); w.writerows(orders)

with (OUT / "t11_customers.csv").open("w", encoding="utf-8-sig", newline="") as fh:
    w = csv.writer(fh); w.writerow(["客户号", "城市", "会员等级"]); w.writerows(customers)

print(f"t10_orders.csv: {len(orders)} 行")
print(f"t11_customers.csv: {len(customers)} 行")
