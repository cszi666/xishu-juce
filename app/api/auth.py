# -*- coding: utf-8 -*-
"""登录：用账号密码换访问令牌。

设计上刻意保持极简：
- 账号密码来自配置（默认 admin / 123），改 .env 即可换；
- 登录成功返回的是**同一个** SQLENS_API_TOKEN，前端存起来当 Bearer 用；
- 因此后端只有一套鉴权逻辑（中间件），登录只是"换取令牌"的入口。

真要上生产，应该换成：密码加盐哈希 + 随机会话令牌 + 过期时间 + HTTPS。
毕设阶段先保证"打开页面要登录、退出后要重新登录"这一层。
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


@router.post("/auth/login")
def login(req: LoginRequest) -> dict:
    s = get_settings()
    ok_user = secrets.compare_digest(req.username, s.admin_user)
    ok_pass = secrets.compare_digest(req.password, s.admin_password)
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=401, detail="账号或密码错误")

    token = s.api_token.strip()
    return {
        "ok": True,
        "token": token,            # 未开启鉴权时为空字符串
        "auth_required": bool(token),
        "username": req.username,
    }


@router.get("/auth/me")
def me() -> dict:
    s = get_settings()
    return {"ok": True, "auth_required": bool(s.api_token.strip()), "username": s.admin_user}
