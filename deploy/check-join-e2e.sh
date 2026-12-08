#!/usr/bin/env bash
# 端到端验证跨数据源关联（上传两张表 → 猜键 → 关联 → 提问）
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

echo "=== 上传 ==="
for f in t10_orders.csv t11_customers.csv; do
  src=/opt/xishujuce/data/testcases/$f
  if [ ! -f "$src" ]; then echo "  缺少 $src"; continue; fi
  code=$(curl -s -o /tmp/j_up.json -w '%{http_code}' -X POST -H "$AUTH" -F "file=@$src" $BASE/api/datasources)
  echo "  $f -> $code"
done

IDS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i["id"] for i in items if i["name"] in ("t10_orders.csv", "t11_customers.csv")]
print(" ".join(hit[-2:]))
')
set -- $IDS
L=${1:-}; R=${2:-}
echo "左=$L 右=$R"
[ -z "$L" ] || [ -z "$R" ] && { echo "没有找到两张表"; exit 1; }

echo "=== 猜关联键 ==="
curl -s -H "$AUTH" "$BASE/api/datasources/join/suggest?left_id=$L&right_id=$R" | python3 -c '
import sys, json
d = json.load(sys.stdin)
print("  左表:", d.get("left_table"), "| 右表:", d.get("right_table"))
print("  候选:", [c["key"] for c in d.get("candidates", [])])
'

echo "=== 执行关联 ==="
BODY=$(python3 -c "
import json, sys
print(json.dumps({'left_id': sys.argv[1], 'right_id': sys.argv[2],
                  'left_key': '客户号', 'right_key': '客户号'}))
" "$L" "$R")
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "$BODY" $BASE/api/datasources/join/run \
  | python3 -c '
import sys, json
d = json.load(sys.stdin)
if "id" not in d:
    print("  失败:", json.dumps(d, ensure_ascii=False)[:200]); raise SystemExit(1)
print("  新数据源:", d["name"], d["id"], "| 表:", [t["name"] for t in d["tables"]], "| 行:", d["tables"][0]["rows"])
open("/tmp/joined_id.txt", "w").write(d["id"])
'

JOINED=$(cat /tmp/joined_id.txt 2>/dev/null || true)
[ -z "$JOINED" ] && exit 1

echo "=== 在关联表上提问 ==="
curl -s -N --max-time 90 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$JOINED\",\"question\":\"各城市的订单金额合计\"}" $BASE/api/chat \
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
print("  SQL:", (data.get("sql") or "")[:180])
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:120])
'
