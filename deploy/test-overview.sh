#!/usr/bin/env bash
# 验证"数据概览"模式：问"这些数据代表什么"应返回解释 + 预览，而不是"无法回答"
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

echo "数据源: $DS"
echo "--- 问：这些数据代表什么 ---"
for q in "这些数据代表什么" "有哪些字段" "能分析什么"; do
  echo "### $q"
  curl -s -N --max-time 90 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$q\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
data = None
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "done":
            data = evt["data"]
if not data:
    print("  (没有结果)"); raise SystemExit
print("  状态:", data.get("status"), "| 预览行:", data.get("row_count"), "| 图表:", (data.get("chart") or {}).get("type"))
print("  解释:", data.get("explanation", "").replace("\n", " ")[:260])
'
done
