#!/usr/bin/env bash
# 验证：城市/省份数据能出地图
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("关联")]
print(hit[0]["id"] if hit else (items[0]["id"] if items else ""))
')
echo "数据源: $DS"

ask() {
  echo "### $1"
  curl -s -N --max-time 90 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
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
chart = data.get("chart") or {}
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"), "| 图表:", chart.get("type"), "| x:", chart.get("x"), "| y:", chart.get("y"))
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:100])
'
}

ask "各城市的订单金额合计"
ask "用地图展示各城市金额"
