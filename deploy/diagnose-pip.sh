#!/usr/bin/env bash
# 诊断：pip 下载大包卡住时，用 curl 直接拉同一个 wheel 测速
set -uo pipefail

MIRROR="https://mirrors.aliyun.com/pypi/simple/duckdb/"
echo "== 抓取 simple 页面 =="
html=$(curl -s --max-time 15 "$MIRROR") || { echo "页面抓取失败"; exit 1; }
url=$(printf '%s' "$html" | grep -o 'href="[^"]*duckdb-2\.0\.1-cp312-abi3-manylinux[^"]*"' | head -1 | cut -d'"' -f2)
if [ -z "$url" ]; then
  echo "没在页面里找到 duckdb-2.0.1 的 manylinux wheel，前 3 个候选："
  printf '%s' "$html" | grep -o 'href="[^"]*duckdb-2\.0\.1[^"]*"' | head -3
  exit 2
fi
case "$url" in
  http*) full="$url" ;;
  *) full="https://mirrors.aliyun.com/pypi/simple/duckdb/$url" ;;
esac
echo "URL: $full"

echo "== curl 下载（60s 上限）=="
curl -s -o /tmp/duckdb-test.whl -w 'http=%{http_code} bytes=%{size_download} speed=%{speed_download}B/s time=%{time_total}s\n' --max-time 60 "$full"
ls -lh /tmp/duckdb-test.whl 2>/dev/null || echo "文件不存在"
rm -f /tmp/duckdb-test.whl
