# -*- coding: utf-8 -*-
"""自动生成评测用例：任何数据源都能跑出非零结果。"""
import pytest
from fastapi.testclient import TestClient

from app import store
from app.evalgen import generate_cases, load_generated
from app.main import app

client = TestClient(app)

CSV = "城市,金额,下单日期,渠道\n广州,100,2025-01-01,线上\n深圳,200,2025-01-02,线下\n上海,50,2025-01-02,线上\n"


def _upload(name, body):
    resp = client.post("/api/datasources", files={"file": (name, body.encode("utf-8"), "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_generate_cases_shape():
    ds_id = _upload("gen_a.csv", CSV)
    ds = store.get_datasource(ds_id)
    cases = generate_cases(ds, limit=20)
    assert len(cases) >= 4
    for c in cases:
        assert c["gold_sql"].upper().lstrip().startswith("SELECT")
        assert c["question"] and c["group"]


def test_autogen_saves_and_counts():
    ds_id = _upload("gen_b.csv", CSV)
    resp = client.post("/api/eval/autogen", json={"datasource_id": ds_id, "limit": 10})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["generated"] >= 4
    saved = load_generated(ds_id)
    assert len(saved) == data["generated"]

    cases = client.get(f"/api/eval/cases?datasource_id={ds_id}").json()
    assert cases["total"] >= data["generated"]
    assert cases["generated"] == data["generated"]


def test_autogen_missing_source():
    assert client.post("/api/eval/autogen", json={"datasource_id": "ds_nope"}).status_code == 404


def test_eval_run_uses_generated_cases():
    """跑评测时，自动生成的用例应计入总数（不再为 0）。"""
    ds_id = _upload("gen_c.csv", CSV)
    client.post("/api/eval/autogen", json={"datasource_id": ds_id, "limit": 6})

    import time

    run = client.post("/api/eval/run", json={"datasource_id": ds_id}).json()
    run_id = run["run_id"]
    for _ in range(60):
        rep = client.get(f"/api/eval/reports/{run_id}").json()
        if rep.get("status") in {"done", "failed"}:
            break
        time.sleep(0.5)
    assert rep["status"] == "done", rep
    assert rep["total"] >= 1, rep


def test_eval_run_rejects_zero_cases():
    """没有用例时明确提示先生成，而不是跑出一个 0 条的报告。"""
    ds_id = _upload("gen_zero.csv", CSV)
    resp = client.post("/api/eval/run", json={"datasource_id": ds_id})
    assert resp.status_code == 400
    assert "生成用例" in resp.json()["detail"]
