#!/usr/bin/env bash
# 对比：宿主机 curl 与容器内 python 下载同一个 wheel，判断是否为容器网络 MTU 问题
set -uo pipefail

html=$(curl -s --max-time 15 https://mirrors.aliyun.com/pypi/simple/duckdb/)
url=$(printf '%s' "$html" | grep -o 'href="[^"]*duckdb-2\.0\.1-cp312-abi3-manylinux[^"]*x86_64[^"]*"' | head -1 | cut -d'"' -f2)
[ -z "$url" ] && { echo "未找到 x86_64 wheel"; exit 2; }
case "$url" in
  http*) full="$url" ;;
  *) full="https://mirrors.aliyun.com/pypi/simple/duckdb/$url" ;;
esac
full="${full%%#*}"
echo "wheel: $(basename "$full")"

echo "== 宿主机 curl =="
curl -s -o /dev/null -w 'bytes=%{size_download} speed=%{speed_download}B/s time=%{time_total}s\n' --max-time 90 "$full"

echo "== 容器内（python:3.12-slim）=="
docker run --rm python:3.12-slim python - "$full" <<'PY'
import sys, time, urllib.request
url = sys.argv[1]
t = time.time()
try:
    with urllib.request.urlopen(url, timeout=45) as r:
        n = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            n += len(chunk)
            if time.time() - t > 60:
                print(f"超时中断，已下 {n/1048576:.1f} MB")
                sys.exit(0)
    print(f"bytes={n} time={time.time()-t:.1f}s speed={n/max(time.time()-t,0.1)/1048576:.2f}MB/s")
except Exception as exc:
    print("容器内下载失败:", type(exc).__name__, str(exc)[:120])
PY

echo "== docker MTU =="
docker network inspect bridge --format '{{.Options}}' 2>/dev/null
ip link show docker0 2>/dev/null | head -1
