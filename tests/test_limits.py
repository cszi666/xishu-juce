# -*- coding: utf-8 -*-
"""限流与上传文件清理。"""
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app, settings

client = TestClient(app)
CSV = "区域,金额\n华东,100\n华南,200\n"


def test_rate_limit_trips(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 2)
    main_module._RATE.clear()
    try:
        codes = [client.get("/api/datasources").status_code for _ in range(3)]
        assert codes[:2] == [200, 200]
        assert codes[2] == 429
    finally:
        main_module._RATE.clear()
        monkeypatch.setattr(settings, "rate_limit_per_min", 240)


def test_health_not_rate_limited(monkeypatch):
    """探活接口不受限流影响，否则负载均衡会误判。"""
    monkeypatch.setattr(settings, "rate_limit_per_min", 1)
    main_module._RATE.clear()
    try:
        codes = [client.get("/api/health").status_code for _ in range(5)]
        assert set(codes) == {200}
    finally:
        main_module._RATE.clear()
        monkeypatch.setattr(settings, "rate_limit_per_min", 240)


def test_delete_removes_raw_upload():
    """删数据源时，原始上传文件也要一起删，避免磁盘只增不减。"""
    up = client.post("/api/datasources",
                     files={"file": ("cleanup_test.csv", CSV.encode("utf-8"), "text/csv")}).json()
    ds_id = up["id"]
    files_before = {p.name for p in settings.upload_dir.glob("*.csv")}
    assert client.delete(f"/api/datasources/{ds_id}").status_code == 200
    files_after = {p.name for p in settings.upload_dir.glob("*.csv")}
    assert len(files_after) < len(files_before)
