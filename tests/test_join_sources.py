# -*- coding: utf-8 -*-
"""跨数据源关联：按关联键把两张表合成一张宽表。"""
from fastapi.testclient import TestClient

from app import store
from app.nl2sql import reset_context, run_pipeline
from app.main import app

client = TestClient(app)

ORDERS = "订单号,客户号,金额\nSO1,C01,100\nSO2,C01,200\nSO3,C02,50\n"
CUSTOMERS = "客户号,城市,会员等级\nC01,上海,金卡\nC02,北京,普通\n"


def _upload(name, body):
    resp = client.post("/api/datasources", files={"file": (name, body.encode("utf-8"), "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_join_suggest_finds_key():
    a = _upload("o1.csv", ORDERS)
    b = _upload("c1.csv", CUSTOMERS)
    data = client.get(f"/api/datasources/join/suggest?left_id={a}&right_id={b}").json()
    keys = [c["key"] for c in data["candidates"]]
    assert "客户号" in keys


def test_join_builds_wide_table_and_is_queryable():
    reset_context()
    a = _upload("o2.csv", ORDERS)
    b = _upload("c2.csv", CUSTOMERS)
    resp = client.post("/api/datasources/join/run", json={
        "left_id": a, "right_id": b, "left_key": "客户号", "right_key": "客户号"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["name"].startswith("关联")
    assert data["tables"][0]["rows"] == 3          # 3 单各有一条客户

    ds = store.get_datasource(data["id"])
    cols = {c["name"] for c in ds["profile"]["tables"][0]["columns"]}
    assert {"城市", "r_城市", "金额"} & cols        # 关联后带上了客户字段

    answer = run_pipeline(ds, "按城市统计金额")
    assert answer["status"] in {"ok", "suspect"}


def test_join_rejects_unknown_key():
    a = _upload("o3.csv", ORDERS)
    b = _upload("c3.csv", CUSTOMERS)
    resp = client.post("/api/datasources/join/run", json={
        "left_id": a, "right_id": b, "left_key": "不存在的列", "right_key": "客户号"})
    assert resp.status_code == 400


def test_join_missing_source():
    a = _upload("o4.csv", ORDERS)
    resp = client.post("/api/datasources/join/run", json={
        "left_id": a, "right_id": "ds_nope", "left_key": "客户号", "right_key": "客户号"})
    assert resp.status_code == 404


def test_join_names_increment():
    a = _upload("o5.csv", ORDERS)
    b = _upload("c5.csv", CUSTOMERS)
    payload = {"left_id": a, "right_id": b, "left_key": "客户号", "right_key": "客户号"}
    n1 = client.post("/api/datasources/join/run", json=payload).json()["name"]
    n2 = client.post("/api/datasources/join/run", json=payload).json()["name"]
    assert n1.startswith("关联") and n2.startswith("关联")
    assert int(n2[2:]) == int(n1[2:]) + 1
