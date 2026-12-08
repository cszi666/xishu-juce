#!/usr/bin/env bash
# 验证合并数据源能同时问到两份数据的字段
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("合并")]
print(hit[0]["id"] if hit else "")
')
if [ -z "$DS" ]; then echo "没有合并数据源"; exit 1; fi
echo "合并数据源: $DS"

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
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"), "| 图表:", (data.get("chart") or {}).get("type"))
if data.get("sql"):
    print("  SQL:", data["sql"][:130])
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:110])
'
}

ask "各区域的金额"
ask "各城市的订单数"
