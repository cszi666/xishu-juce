#!/usr/bin/env bash
# 回归上一轮修的三处：min/max 误报、图像同义词、追问沿用
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS_TMALL=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("tmall")]
print((hit or items)[0]["id"])
')
DS_T1=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("t1_")]
print((hit or items)[0]["id"])
')

ask() {
  local ds="$1"; local q="$2"
  echo "### [$ds] $q"
  curl -s -N --max-time 120 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$ds\",\"question\":\"$q\"}" $BASE/api/chat \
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
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"), "| 图表:", (data.get("chart") or {}).get("type"))
if data.get("verification", {}).get("findings"):
    for f in data["verification"]["findings"]:
        print("  提示:", f.get("code"), f.get("message"))
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:120])
'
}

ask "$DS_TMALL" "单笔订单的最低金额"
ask "$DS_TMALL" "单笔订单的最高金额"
ask "$DS_T1" "总金额多少"
ask "$DS_T1" "使用图像来展示"
ask "$DS_T1" "各区域的金额"
ask "$DS_T1" "那用饼图呢"
