#!/usr/bin/env bash
# 复现用户刚才的追问序列，检查是否还会反复反问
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
echo "数据源: $DS"

ask() {
  echo "### $1"
  curl -s -N --max-time 120 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$1\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
data = None; stages = []
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "stage":
            stages.append(evt.get("stage"))
        if evt["event"] == "done":
            data = evt["data"]
if not data:
    print("  (无结果)"); raise SystemExit
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"), "| 图表:", (data.get("chart") or {}).get("type"))
print("  阶段:", ",".join(stages))
if data.get("sql"):
    print("  SQL :", data["sql"][:130])
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:150])
'
}

ask "总金额多少"
ask "那总金额能放到原来表做一个柱状图吗？"
ask "横坐标为区域纵坐标为金额"
ask "这表代表什么？"
