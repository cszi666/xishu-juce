# -*- coding: utf-8 -*-
"""登录接口测试。"""
from fastapi.testclient import TestClient

from app.main import app, settings

client = TestClient(app)


def test_login_ok_without_token(monkeypatch):
    """未开启鉴权时：登录成功但 token 为空，auth_required=False。"""
    monkeypatch.setattr(settings, "api_token", "")
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "123"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["auth_required"] is False
    assert body["token"] == ""


def test_login_ok_with_token(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "secret-token-abc")
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "123"})
    body = resp.json()
    assert body["auth_required"] is True
    assert body["token"] == "secret-token-abc"


def test_login_wrong_password():
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401
    assert "账号或密码错误" in resp.json()["detail"]


def test_login_wrong_user():
    resp = client.post("/api/auth/login", json={"username": "root", "password": "123"})
    assert resp.status_code == 401


def test_login_empty_fields_rejected():
    resp = client.post("/api/auth/login", json={"username": "", "password": ""})
    assert resp.status_code == 422


def test_me_requires_token_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "secret-token-abc")
    assert client.get("/api/auth/me").status_code == 401
    ok = client.get("/api/auth/me", headers={"Authorization": "Bearer secret-token-abc"})
    assert ok.status_code == 200
    assert ok.json()["auth_required"] is True
