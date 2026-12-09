# -*- coding: utf-8 -*-
"""评测接口：发起一次评测、轮询报告。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import evalgen, evals, store

router = APIRouter(tags=["eval"])


class EvalRequest(BaseModel):
    datasource_id: str | None = None


@router.post("/eval/run")
def run_eval(req: EvalRequest) -> dict:
    if req.datasource_id:
        ds = store.get_datasource(req.datasource_id)
        if not ds:
            raise HTTPException(status_code=404, detail="数据源不存在")
        tables = [t["name"] for t in ds["profile"]["tables"]]
        builtin = [c for c in evals.load_cases() if any(t in (c.get("gold_sql") or "") for t in tables)]
        gen = [c for c in evalgen.load_generated(req.datasource_id)
               if any(t in (c.get("gold_sql") or "") for t in tables)]
        if not builtin and not gen:
            raise HTTPException(
                status_code=400,
                detail="该数据源还没有评测用例：内置评测集是按 tmall/sales/courses 写的。请先点「生成用例」。",
            )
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

class AutogenReq(BaseModel):
    datasource_id: str
    limit: int = Field(default=20, ge=3, le=60)


@router.post("/eval/autogen")
def autogen(req: AutogenReq) -> dict:
    """为当前数据源自动生成评测用例（生成的 SQL 都已实际执行验证）。"""
    try:
        return evalgen.autogen(req.datasource_id, req.limit)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/eval/cases")
def list_cases(datasource_id: str) -> dict:
    """查看某数据源当前可用的评测用例数量与样例。"""
    ds = store.get_datasource(datasource_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")
    tables = [t["name"] for t in ds["profile"]["tables"]]
    file_cases = [c for c in evals.load_cases() if any(t in (c.get("gold_sql") or "") for t in tables)]
    gen = [c for c in evalgen.load_generated(datasource_id)
           if any(t in (c.get("gold_sql") or "") for t in tables)]
    return {"datasource_id": datasource_id, "builtin": len(file_cases), "generated": len(gen),
            "total": len(file_cases) + len(gen), "sample": (gen or file_cases)[:3]}