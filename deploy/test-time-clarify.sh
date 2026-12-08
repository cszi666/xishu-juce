#!/usr/bin/env bash
# 验证相对时间与澄清：这两类之前都是 unsupported
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
tmall = [i for i in items if i["name"].startswith("tmall")]
print((tmall or items)[0]["id"])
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
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"), "| 图表:", (data.get("chart") or {}).get("type"))
if data.get("sql"):
    print("  SQL :", data["sql"][:140])
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:220])
if data.get("suggestions"):
    print("  建议:", " / ".join(data["suggestions"]))
'
}

ask "近 30 天的趋势"
ask "做个数据分析"
ask "最近 7 天的订单量"
