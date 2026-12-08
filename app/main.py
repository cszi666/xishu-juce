# -*- coding: utf-8 -*-
"""SQLens 应用入口。

    uvicorn app.main:app --reload --port 8000

默认以 mock 模式启动：不需要任何 API key 就能完整演示“上传 → 提问 → SQL → 图表 → 轨迹”。
接真实模型只需在 .env 里写三行：
    SQLENS_LLM_MODE=live
    SQLENS_LLM_API_KEY=sk-xxx
    SQLENS_LLM_BASE_URL=https://api.deepseek.com/v1
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import store
from app.api import admin, auth, chat, datasources, evals_api, sql, stats as stats_api, traces
from app.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s")

settings = get_settings()

app = FastAPI(
    title="析数俱测 API",
    version="0.1.0",
    description="自然语言数据分析：上传数据 → 中文提问 → SQL → 图表 → 轨迹与评测",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, admin, datasources, chat, sql, traces, evals_api, stats_api):
    app.include_router(module.router, prefix="/api")


@app.middleware("http")
async def require_token(request: Request, call_next):
    """留空 SQLENS_API_TOKEN 时不校验（仅限本地）；上公网必须设置。"""
    token = settings.api_token.strip()
    path = request.url.path
    # 登录接口本身不能要求令牌，健康检查留给探活
    public = path in {"/api/health", "/api/auth/login"}
    if token and path.startswith("/api/") and not public:
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {token}":
            return JSONResponse(
                {"detail": "未授权：请在请求头带上 Authorization: Bearer <token>"},
                status_code=401,
            )
    return await call_next(request)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_mode": "live" if (settings.llm_mode == "live" and settings.llm_api_key) else "mock",
        "model": settings.llm_model if settings.llm_mode == "live" else "mock-rule-engine",
        "meta_backend": store.backend_name(),
        "auth": bool(settings.api_token.strip()),
        "max_rows": settings.max_rows,
        "max_repair_attempts": settings.max_repair_attempts,
        "stats": store.stats(),
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(settings.web_dir / "index.html"))


if settings.web_dir.exists():
    app.mount("/static", StaticFiles(directory=str(settings.web_dir)), name="static")
