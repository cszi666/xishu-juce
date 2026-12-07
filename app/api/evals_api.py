# -*- coding: utf-8 -*-
"""评测接口：发起一次评测、轮询报告。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app import evals, store

router = APIRouter(tags=["eval"])


class EvalRequest(BaseModel):
    datasource_id: str | None = None


@router.post("/eval/run")
def run_eval(req: EvalRequest) -> dict:
    if req.datasource_id:
        ds = store.get_datasource(req.datasource_id)
    else:
        items = store.list_datasources()
        ds = items[0] if items else None
    if not ds:
        raise HTTPException(status_code=404, detail="没有可评测的数据源，请先上传文件")
    run_id = evals.start_eval(ds)
    return {"run_id": run_id, "total": len(evals.load_cases())}


@router.get("/eval/reports/latest")
def latest_report() -> dict:
    report = store.latest_eval_run()
    if not report:
        raise HTTPException(status_code=404, detail="还没有完成的评测记录")
    return report


@router.get("/eval/reports/{run_id}")
def get_report(run_id: str) -> dict:
    report = store.get_eval_run(run_id)
    if not report:
        raise HTTPException(status_code=404, detail="评测记录不存在")
    return report
