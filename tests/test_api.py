# -*- coding: utf-8 -*-
"""HTTP 层冒烟测试：接口契约就是前端契约。"""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.test_pipeline import make_sales_csv

client = TestClient(app)


@pytest.fixture(scope="module")
def uploaded():
    resp = client.post("/api/datasources",
                       files={"file": ("sales.csv", make_sales_csv(), "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health():
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert data["llm_mode"] == "mock"


def test_upload_returns_profile(uploaded):
    assert uploaded["tables"][0]["name"] == "sales"
    assert uploaded["tables"][0]["rows"] == 200
    assert uploaded["tables"][0]["columns"]


def test_list_datasources(uploaded):
    items = client.get("/api/datasources").json()["items"]
    assert any(i["id"] == uploaded["id"] for i in items)


def test_reject_bad_file():
    resp = client.post("/api/datasources", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert resp.status_code == 400


def test_sql_validate_blocks_drop(uploaded):
    resp = client.post("/api/sql/validate",
                       json={"datasource_id": uploaded["id"], "sql": "DROP TABLE sales"})
    assert resp.status_code == 200
    assert resp.json()["ok"] is False


def test_sql_execute(uploaded):
    resp = client.post("/api/sql/execute", json={
        "datasource_id": uploaded["id"],
        "sql": "SELECT 区域, COUNT(*) FROM sales GROUP BY 1 ORDER BY 2 DESC",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["row_count"] == 3
    assert body["columns"][0] == "区域"


def test_chat_stream(uploaded):
    events = []
    with client.stream("POST", "/api/chat", json={
        "datasource_id": uploaded["id"],
        "question": "按区域统计销售金额",
    }) as resp:
        assert resp.status_code == 200
        for line in resp.iter_lines():
            if not line or not line.startswith("data: "):
                continue
            events.append(json.loads(line[6:]))
            if events[-1]["event"] in {"done", "error"}:
                break
    assert events[0]["event"] == "stage"
    assert events[-1]["event"] == "done", events[-1]
    answer = events[-1]["data"]
    assert answer["row_count"] == 3
    assert answer["chart"] is not None
    assert answer["sql"]


def test_trace_lookup(uploaded):
    with client.stream("POST", "/api/chat", json={
        "datasource_id": uploaded["id"], "question": "一共多少条订单",
    }) as resp:
        done = None
        for line in resp.iter_lines():
            if line.startswith("data: "):
                evt = json.loads(line[6:])
                if evt["event"] == "done":
                    done = evt["data"]
    trace = client.get(f"/api/traces/{done['trace_id']}").json()
    assert trace["status"] == "ok"
    assert trace["steps"]


def test_eval_run_and_report(uploaded):
    run = client.post("/api/eval/run", json={"datasource_id": uploaded["id"]}).json()
    run_id = run["run_id"]
    report = None
    for _ in range(60):
        resp = client.get(f"/api/eval/reports/{run_id}")
        assert resp.status_code == 200
        report = resp.json()
        if report["status"] == "done":
            break
        time.sleep(0.5)
    assert report["status"] == "done", report
    assert report["total"] > 0
    assert 0.0 <= report["ex_rate"] <= 1.0
    assert isinstance(report["groups"], dict)

def test_delete_datasource():
    """单独上传一份再删，避免影响其它用例。"""
    up = client.post("/api/datasources",
                     files={"file": ("tmp_del.csv", make_sales_csv(20), "text/csv")}).json()
    ds_id = up["id"]
    resp = client.delete(f"/api/datasources/{ds_id}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["ok"] is True
    assert client.get(f"/api/datasources/{ds_id}").status_code == 404
    assert client.delete(f"/api/datasources/{ds_id}").status_code == 404
