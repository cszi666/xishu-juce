# -*- coding: utf-8 -*-
"""多数据源合并：选两份数据一起分析。"""
from fastapi.testclient import TestClient

from app import store
from app.nl2sql import reset_context, run_pipeline
from app.main import app

client = TestClient(app)

A = "区域,金额\n华东,100\n华南,200\n"
B = "月份,订单数\n2025-01,10\n2025-02,20\n"


def _upload(name, body):
    resp = client.post("/api/datasources", files={"file": (name, body.encode("utf-8"), "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_combine_two_sources():
    reset_context()
    a = _upload("combo_a.csv", A)
    b = _upload("combo_b.csv", B)

    resp = client.post("/api/datasources/combine", json={"ids": [a, b]})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["members"] == [a, b]
    names = [t["name"] for t in data["tables"]]
    assert len(names) == 2, names

    ds = store.get_datasource(data["id"])
    assert ds and len(ds["profile"]["tables"]) == 2

    # 合并后两个表都能问
    answer = run_pipeline(ds, "各区域的金额")
    assert answer["status"] in {"ok", "suspect"}
    answer2 = run_pipeline(ds, "各月份的订单数")
    assert answer2["status"] in {"ok", "suspect"}


def test_combine_requires_two_ids():
    one = _upload("combo_c.csv", A)
    resp = client.post("/api/datasources/combine", json={"ids": [one]})
    assert resp.status_code == 422


def test_combine_missing_source():
    a = _upload("combo_d.csv", A)
    resp = client.post("/api/datasources/combine", json={"ids": [a, "ds_not_exist"]})
    assert resp.status_code == 404


def test_combine_same_table_names_do_not_clash():
    """两份同名列的表合并时，后一份改名，不能互相覆盖。"""
    a = _upload("dup1.csv", A)
    b = _upload("dup2.csv", A)
    data = client.post("/api/datasources/combine", json={"ids": [a, b]}).json()
    names = [t["name"] for t in data["tables"]]
    assert len(names) == 2 and len(set(names)) == 2, names
