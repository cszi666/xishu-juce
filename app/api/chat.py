# -*- coding: utf-8 -*-
"""对话接口：SSE 流式返回“检索 → 生成 → 校验 → 执行 → 结论”的过程。"""
from __future__ import annotations

import asyncio
import json
import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import store
from app.nl2sql import run_pipeline

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    datasource_id: str
    question: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = None


@router.post("/chat")
async def chat(req: ChatRequest) -> StreamingResponse:
    ds = store.get_datasource(req.datasource_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在，请先上传文件")

    # "评测 / 跑个评测"这类输入直接触发评测，不用去点按钮
    if is_eval_command(req.question):
        return StreamingResponse(
            _eval_stream(ds),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
        )

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def emit(event: dict) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, event)

        def work() -> None:
            try:
                answer = run_pipeline(ds, req.question, emit)
                emit({"event": "done", "data": answer})
            except Exception as exc:  # noqa: BLE001
                emit({"event": "error", "data": {"message": str(exc), "stage": "pipeline"}})
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        threading.Thread(target=work, daemon=True).start()
        while True:
            item = await queue.get()
            if item is None:
                break
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
EVAL_COMMANDS = ("评测", "测评", "跑评测", "开始评测", "跑个评测", "测试一下", "测一下")


def is_eval_command(question: str) -> bool:
    """输入框里直接说"评测/跑评测"就当命令，而不是当成查数问题。"""
    q = question.strip().rstrip("。.!！?？")
    return len(q) <= 10 and any(w in q for w in EVAL_COMMANDS)

async def _eval_stream(ds: dict):
    """把评测也做成 SSE：前端体验与问答一致。"""
    import asyncio

    from app import evalgen, evals

    def send(event: dict) -> str:
        return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    tables = [t["name"] for t in ds["profile"]["tables"]]
    builtin = [c for c in evals.load_cases() if any(t in (c.get("gold_sql") or "") for t in tables)]
    generated = [c for c in evalgen.load_generated(ds["id"]) if any(t in (c.get("gold_sql") or "") for t in tables)]

    if not builtin and not generated:
        yield send({"event": "stage", "stage": "eval", "message": "没有现成用例，按字段自动生成…", "data": {}})
        try:
            result = evalgen.autogen(ds["id"], 20)
            generated = evalgen.load_generated(ds["id"])
        except Exception as exc:  # noqa: BLE001
            yield send({"event": "done", "data": {
                "status": "explain", "sql": "", "columns": [], "rows": [], "row_count": 0,
                "chart": None, "explanation": f"生成用例失败：{exc}", "trace_id": "",
                "latency_ms": 0, "tokens": {"prompt": 0, "completion": 0}, "cost_usd": 0.0,
                "verification": {"level": "ok", "findings": [], "summary_cn": ""},
                "attempts": 0, "suggestions": [],
            }})
            return
        yield send({"event": "stage", "stage": "eval", "message": f"已生成 {len(generated)} 条用例", "data": {}})

    total = len(builtin) + len(generated)
    yield send({"event": "stage", "stage": "eval", "message": f"开始评测（{total} 条用例）…", "data": {}})
    run_id = evals.start_eval(ds)
    await asyncio.sleep(0.2)
    yield send({"event": "done", "data": {
        "status": "eval", "sql": "", "columns": [], "rows": [], "row_count": 0,
        "chart": None, "trace_id": "",
        "explanation": f"已开始评测：{total} 条用例（内置 {len(builtin)} + 生成 {len(generated)}）。"
                       "完成后会显示准确率、分组表现与失败样例。",
        "run_id": run_id, "latency_ms": 0, "tokens": {"prompt": 0, "completion": 0},
        "cost_usd": 0.0, "attempts": 0, "suggestions": [],
        "verification": {"level": "ok", "findings": [], "summary_cn": ""},
    }})