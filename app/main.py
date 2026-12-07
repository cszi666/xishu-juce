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

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import store
from app.api import chat, datasources, evals_api, sql, traces
from app.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s | %(message)s")

settings = get_settings()

app = FastAPI(
    title="SQLens API",
    version="0.1.0",
    description="自然语言数据分析：上传数据 → 中文提问 → SQL → 图表 → 轨迹与评测",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (datasources, chat, sql, traces, evals_api):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_mode": "live" if (settings.llm_mode == "live" and settings.llm_api_key) else "mock",
        "model": settings.llm_model if settings.llm_mode == "live" else "mock-rule-engine",
        "meta_backend": store.backend_name(),
        "max_rows": settings.max_rows,
        "max_repair_attempts": settings.max_repair_attempts,
        "stats": store.stats(),
    }


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(settings.web_dir / "index.html"))


if settings.web_dir.exists():
    app.mount("/static", StaticFiles(directory=str(settings.web_dir)), name="static")
