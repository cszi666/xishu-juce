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
    # 骨架阶段只做轻量实现：最近 20 条由 SQLite 直接取
    items = []
    for ds in store.list_datasources()[:1]:
        items.append({"datasource_id": ds["id"], "datasource": ds["name"]})
    return {"items": items, "note": "列表接口在 P1 完善为分页查询", "limit": limit}
