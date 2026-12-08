# -*- coding: utf-8 -*-
"""管理后台接口测试。"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
CSV = "区域,金额\n华东,100\n华南,200\n华北,300\n"


def _upload(name="admin_test.csv"):
    resp = client.post("/api/datasources", files={"file": (name, CSV.encode("utf-8"), "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def _ask(ds_id: str, question: str) -> dict:
    with client.stream("POST", "/api/chat",
                       json={"datasource_id": ds_id, "question": question}) as resp:
        last = None
        for line in resp.iter_lines():
            if line.startswith("data: "):
                import json
                evt = json.loads(line[6:])
                if evt["event"] in {"done", "error"}:
                    last = evt
    return last


def test_admin_overview_shape():
    ds_id = _upload()
    _ask(ds_id, "按区域统计金额")

    data = client.get("/api/admin/overview").json()
    assert set(data) == {"stats", "daily", "recent", "sources"}
    assert data["stats"]["datasources"] >= 1
    assert data["stats"]["traces"] >= 1
    assert len(data["daily"]) == 7
    assert all("date" in d and "questions" in d for d in data["daily"])
    assert isinstance(data["recent"], list)
    if data["recent"]:
        row = data["recent"][0]
        assert {"trace_id", "question", "status", "latency_ms"} <= set(row)
    assert all("id" in s and "tables" in s for s in data["sources"])


def test_admin_overview_respects_limit():
    data = client.get("/api/admin/overview?limit=1&days=3").json()
    assert len(data["daily"]) == 3
    assert len(data["recent"]) <= 1


def test_trace_steps_endpoint():
    ds_id = _upload("steps_test.csv")
    done = _ask(ds_id, "各区域的金额合计")
    trace_id = done["data"]["trace_id"]

    steps = client.get(f"/api/admin/traces/{trace_id}/steps").json()
    assert steps["ok"] is True
    assert steps["trace_id"] == trace_id
    assert len(steps["steps"]) >= 3
    assert {s["stage"] for s in steps["steps"]} >= {"retrieve", "generate", "execute"}


def test_trace_steps_missing():
    data = client.get("/api/admin/traces/tr_does_not_exist/steps").json()
    assert data["ok"] is False

def test_concurrent_reads_are_safe():
    """并发读不能把连接用坏（MySQL 下会报 Packet sequence number wrong）。"""
    import concurrent.futures as cf
    ds_id = _upload("concurrent.csv")
    _ask(ds_id, "按区域统计金额")

    def hit(_i):
        return client.get("/api/admin/overview?limit=5").status_code

    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(hit, range(8)))
    assert codes.count(200) >= 6, codes

def test_overview_counts_unsupported_separately():
    ds_id = _upload("unsup.csv")
    done = _ask(ds_id, "各年级的平均成绩是多少")   # 数据里没有年级 → unsupported
    assert done["data"].get("status") == "unsupported"
    stats = client.get("/api/admin/overview").json()["stats"]
    assert stats["unsupported"] >= 1
