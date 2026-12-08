# -*- coding: utf-8 -*-
"""真实数据里"订单编号""客户编号"这类列名引发的误报回归。"""
import pytest

from app import store
from app.duck import ingest
from app.verify import verify

CSV = """订单编号,总金额,收货地址
1,178.8,上海
2,99.0,北京
3,258.5,广东
"""


@pytest.fixture(scope="module")
def ds():
    db_path, profile = ingest("v_orders.csv", CSV.encode("utf-8"))
    return store.add_datasource("v_orders.csv", "v_orders.csv", db_path, profile)


def result(value):
    return {"columns": ["v"], "rows": [[value]], "row_count": 1}


@pytest.mark.parametrize("question", [
    "单笔订单的最低金额",
    "单笔订单的最高金额",
    "订单一共有多少笔",
    "这些订单的金额合计",
])
def test_order_as_plain_noun_not_field(ds, question):
    out = verify(ds, 'SELECT MIN("总金额") FROM v_orders', result(99.0), question)
    assert not any(f["code"] == "FIELD_MISSING" for f in out["findings"]), out["findings"]


def test_grouping_phrase_still_flags(ds):
    """真的按某个维度分组、SQL 却没用这个字段时，仍要提醒。"""
    out = verify(ds, 'SELECT "收货地址", MIN("总金额") FROM v_orders GROUP BY 1',
                 {"columns": ["收货地址", "v"], "rows": [["上海", 1.0]], "row_count": 1},
                 "按订单统计最低金额")
    codes = [f["code"] for f in out["findings"]]
    assert "FIELD_MISSING" in codes
