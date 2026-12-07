# -*- coding: utf-8 -*-
"""轨迹查询：前端 trace 面板的数据来源。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app import store

router = APIRouter(tags=["traces"])


@router.get("/traces/{trace_id}")
def get_trace(trace_id: str) -> dict:
    trace = store.get_trace(trace_id)
    if not trace:
        raise HTTPException(status_code=404, detail="轨迹不存在")
    return trace


@router.get("/traces")
def list_traces(limit: int = 20) -> dict:
    rows = store.recent_traces(limit=min(max(limit, 1), 200))
    return {"items": rows}
