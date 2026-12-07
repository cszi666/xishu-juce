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
