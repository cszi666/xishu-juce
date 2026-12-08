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


def test_rename_datasource():
    ds_id = _upload("rename_me.csv", A)
    resp = client.patch(f"/api/datasources/{ds_id}", json={"name": "我的销售数据"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "我的销售数据"
    assert client.get(f"/api/datasources/{ds_id}").json()["name"] == "我的销售数据"


def test_rename_rejects_blank():
    ds_id = _upload("rename_blank.csv", A)
    assert client.patch(f"/api/datasources/{ds_id}", json={"name": "   "}).status_code == 422


def test_rename_missing_source():
    assert client.patch("/api/datasources/ds_nope", json={"name": "x"}).status_code == 404


def test_merge_default_names_increment():
    from app import store

    a = _upload("merge_n1.csv", A)
    b = _upload("merge_n2.csv", B)
    first = client.post("/api/datasources/combine", json={"ids": [a, b]}).json()["name"]
    second = client.post("/api/datasources/combine", json={"ids": [a, b]}).json()["name"]
    assert first.startswith("合并") and second.startswith("合并")
    assert first != second
    n1 = int(first[2:]); n2 = int(second[2:])
    assert n2 == n1 + 1
