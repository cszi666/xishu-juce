# -*- coding: utf-8 -*-
"""多表 JOIN：护栏放行、验证层提示、真实执行正确。"""
import pytest

from app.duck import execute, ingest
from app.guard import validate
from app.verify import verify

ORDERS = """订单号,客户号,金额
SO1,C01,100
SO2,C01,200
SO3,C02,50
"""
CUSTOMERS = """客户号,城市,会员等级
C01,上海,金卡
C02,北京,普通
"""

JOIN_SQL = (
    'SELECT c."城市", SUM(o."金额") AS "金额" '
    'FROM t10_orders AS o JOIN t11_customers AS c ON o."客户号" = c."客户号" '
    'GROUP BY 1 ORDER BY 2 DESC'
)


def _build():
    """用应用自己的数据目录建库（工作区的临时目录可能被沙箱限制写入）。"""
    import uuid

    import duckdb

    from app.config import get_settings

    db = get_settings().data_dir / f"test_join_{uuid.uuid4().hex[:8]}.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(db))
    conn.execute("CREATE TABLE t10_orders AS SELECT * FROM (VALUES ('SO1','C01',100.0),('SO2','C01',200.0),('SO3','C02',50.0)) AS t(订单号,客户号,金额)")
    conn.execute("CREATE TABLE t11_customers AS SELECT * FROM (VALUES ('C01','上海','金卡'),('C02','北京','普通')) AS t(客户号,城市,会员等级)")
    conn.close()
    return db


def test_guard_allows_join():
    r = validate(JOIN_SQL, ["t10_orders", "t11_customers"])
    assert r["ok"], r["reason"]
    assert "JOIN" in r["sql"].upper()


def test_guard_still_blocks_unknown_table():
    r = validate('SELECT * FROM secret_table', ["t10_orders", "t11_customers"])
    assert not r["ok"]


def test_join_executes_correctly():
    db = _build()
    out = execute(db, JOIN_SQL)
    rows = {row[0]: row[1] for row in out["rows"]}
    assert rows["上海"] == 300.0
    assert rows["北京"] == 50.0


def test_verify_flags_join_info():
    db = _build()
    out = execute(db, JOIN_SQL)
    profile = {"tables": [
        {"name": "t10_orders", "rows": 3, "columns": [
            {"name": "客户号", "type": "VARCHAR", "distinct": 2, "samples": ["C01"]}]},
        {"name": "t11_customers", "rows": 2, "columns": [
            {"name": "客户号", "type": "VARCHAR", "distinct": 2, "samples": ["C01"]}]},
    ]}
    ds = {"profile": profile}
    result = verify(ds, JOIN_SQL, out, "各城市的订单金额合计")
    codes = [f["code"] for f in result["findings"]]
    assert "JOIN_FANOUT" in codes
    assert result["level"] != "block"
