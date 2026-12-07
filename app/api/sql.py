# -*- coding: utf-8 -*-
"""SQL 校验与执行：给“编辑 SQL 后重跑”用，入口与对话共用同一套护栏。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import store
from app.duck import QueryError, QueryTimeout, execute
from app.guard import validate

router = APIRouter(tags=["sql"])


class SqlRequest(BaseModel):
    datasource_id: str
    sql: str = Field(min_length=1, max_length=8000)


def _ds_or_404(ds_id: str) -> dict:
    ds = store.get_datasource(ds_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")
    return ds


@router.post("/sql/validate")
def validate_sql(req: SqlRequest) -> dict:
    ds = _ds_or_404(req.datasource_id)
    result = validate(req.sql, [t["name"] for t in ds["profile"]["tables"]])
    return result


@router.post("/sql/execute")
def execute_sql(req: SqlRequest) -> dict:
    ds = _ds_or_404(req.datasource_id)
    check = validate(req.sql, [t["name"] for t in ds["profile"]["tables"]])
    if not check["ok"]:
        raise HTTPException(status_code=400, detail=check["reason"])
    try:
        return execute(ds["db_path"], check["sql"])
    except QueryTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except QueryError as exc:
        raise HTTPException(status_code=400, detail=f"执行失败：{exc}") from exc
