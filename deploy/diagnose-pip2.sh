#!/usr/bin/env bash
# 定位"pip 卡住"到底卡在哪个环节：宿主机 curl / 容器 curl / 容器 pip，同一下载目标
set -uo pipefail
PKG=numpy
VER=2.0.1
MIRROR=https://mirrors.aliyun.com/pypi/simple/$PKG/

html=$(curl -s --max-time 15 "$MIRROR")
url=$(printf '%s' "$html" | grep -o "href=\"[^\"]*${PKG}-${VER}-cp312-cp312-manylinux[^\"]*x86_64[^\"]*\"" | head -1 | cut -d'"' -f2)
[ -z "$url" ] && { echo "没找到 $PKG $VER 的 x86_64 wheel"; exit 2; }
case "$url" in http*) full="$url" ;; *) full="https://mirrors.aliyun.com/pypi/simple/$PKG/$url" ;; esac
full="${full%%#*}"
echo "file: $(basename "$full")"

echo "== 1) 宿主机 curl（30s 上限）=="
curl -s -o /dev/null -w '  bytes=%{size_download} speed=%{speed_download}B/s time=%{time_total}s\n' --max-time 30 "$full"

echo "== 2) 容器 curl（--network host，30s 上限）=="
docker run --rm --network host curlimages/curl:latest -s -o /dev/null -w '  http=%{http_code} bytes=%{size_download} speed=%{speed_download}B/s time=%{time_total}s\n' --max-time 30 "$full" 2>&1 | tail -2

echo "== 3) 容器 pip --no-deps（--network host，60s 上限）=="
timeout 60 docker run --rm --network host -v /tmp/wheeltest:/w python:3.12-slim \
  pip download --no-deps --only-binary=:all: -q -d /w -i https://mirrors.aliyun.com/pypi/simple/ "${PKG}==${VER}" 2>&1 | tail -3
ls -lh /tmp/wheeltest 2>/dev/null | tail -2
rm -rf /tmp/wheeltest
