#!/usr/bin/env bash
# 回归：礼貌式追问（能否…吗？）是否沿用上一轮
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("t1_")]
print((hit or items)[0]["id"])
')

ask() {
  echo "### $1"
  curl -s -N --max-time 120 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$1\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
data = None
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "done":
            data = evt["data"]
if not data:
    print("  (无结果)"); raise SystemExit
print("  状态:", data.get("status"), "| 图表:", (data.get("chart") or {}).get("type"), "| 行数:", data.get("row_count"))
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:100])
'
}

ask "各渠道的金额"
ask "能否在原来表中用金额字段制作一个柱状图？"
