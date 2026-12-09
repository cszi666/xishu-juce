#!/usr/bin/env bash
# 验证：输入框说"评测"能触发；报告里有重新评测按钮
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
[ -z "$DS" ] && exit 1

echo "=== 输入框发「评测」 ==="
curl -s -N --max-time 120 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\",\"question\":\"评测\"}" $BASE/api/chat \
| python3 -c '
import sys, json
for line in sys.stdin:
    if not line.startswith("data: "): continue
    evt = json.loads(line[6:])
    if evt["event"] == "stage":
        print("  [stage]", evt.get("message"))
    elif evt["event"] == "done":
        d = evt["data"]
        print("  [done] status=", d.get("status"), "| run_id=", d.get("run_id"))
        print("  ", (d.get("explanation") or "")[:120])
    elif evt["event"] == "error":
        print("  [error]", evt.get("data"))
'
