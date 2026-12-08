# -*- coding: utf-8 -*-
"""数据源：上传、剖析、列表。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, UploadFile

from app import store
from app.config import get_settings
from app.duck import QueryError, ingest, profile_db, resolve_db_path

router = APIRouter(tags=["datasources"])


@router.get("/datasources")
def list_datasources() -> dict:
    items = []
    for ds in store.list_datasources():
        items.append({
            "id": ds["id"],
            "name": ds["name"],
            "created_at": ds["created_at"],
            "tables": [{"name": t["name"], "rows": t["rows"]} for t in ds["profile"]["tables"]],
        })
    return {"items": items}


@router.post("/datasources")
async def upload_datasource(file: UploadFile) -> dict:
    filename = file.filename or "upload.csv"
    data = await file.read()
    if len(data) > 200 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件超过 200 MB，请先在本地裁剪")
    try:
        db_path, profile = ingest(filename, data)
    except QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"解析失败：{exc}") from exc

    ds = store.add_datasource(name=filename, filename=filename, db_path=db_path, profile=profile)
    return {
        "id": ds["id"],
        "name": ds["name"],
        "tables": profile["tables"],
    }


@router.get("/datasources/{ds_id}")
def get_datasource(ds_id: str) -> dict:
    ds = store.get_datasource(ds_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")
    return {"id": ds["id"], "name": ds["name"], "tables": ds["profile"]["tables"]}


@router.post("/datasources/{ds_id}/reprofile")
def reprofile(ds_id: str) -> dict:
    ds = store.get_datasource(ds_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")
    tables = profile_db(ds["db_path"])
    ds["profile"] = {"tables": tables}
    return {"id": ds_id, "tables": tables}
@router.delete("/datasources/{ds_id}")
def delete_datasource(ds_id: str) -> dict:
    """删除数据源：元数据、DuckDB 文件、原始上传文件一起清掉。"""
    ds = store.get_datasource(ds_id)
    if not ds:
        raise HTTPException(status_code=404, detail="数据源不存在")

    store.delete_datasource(ds_id)

    removed = []
    try:
        db_file = resolve_db_path(ds["db_path"])
        token = db_file.stem
        if db_file.exists():
            db_file.unlink()
            removed.append(db_file.name)
        # 原始上传文件与 DuckDB 同名（同一 token），一并清掉，避免磁盘只增不减
        s = get_settings()
        for suffix in (".csv", ".parquet"):
            raw = s.upload_dir / f"{token}{suffix}"
            if raw.exists():
                raw.unlink()
                removed.append(raw.name)
    except OSError:
        pass


    return {"ok": True, "deleted": ds_id, "files_removed": removed}