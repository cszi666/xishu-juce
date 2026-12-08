#!/usr/bin/env bash
# 在服务器上预下载所有依赖的 wheel（用容器跑 pip，宿主机无需 python/pip）
# 之后 docker compose build 会走离线安装，避免 buildkit 下载大包时卡住。
set -euo pipefail

ROOT=/opt/xishujuce
MIRROR=${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}

mkdir -p "$ROOT/wheels"
echo "== 目标目录：$ROOT/wheels =="
echo "== 镜像源：$MIRROR =="

docker run --rm \
  -v "$ROOT/wheels:/wheels" \
  -v "$ROOT/requirements.txt:/requirements.txt:ro" \
  python:3.12-slim \
  sh -c "pip download -q --only-binary=:all: -r /requirements.txt -d /wheels -i $MIRROR" \
  && echo "下载完成" || echo "!! 下载失败"

echo "== 已下载 =="
ls -lh "$ROOT/wheels"/*.whl 2>/dev/null | awk '{print $5, $9}' | head -30
echo "总计：$(ls "$ROOT/wheels"/*.whl 2>/dev/null | wc -l) 个 wheel，$(du -sh "$ROOT/wheels" 2>/dev/null | cut -f1)"
