#!/usr/bin/env bash
# 验证多表 JOIN：上传订单表 + 客户表 → 合并 → 问跨表问题
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

echo "=== 上传两张表 ==="
for f in t10_orders.csv t11_customers.csv; do
  code=$(curl -s -o /tmp/up.json -w '%{http_code}' -X POST -H "$AUTH" -F "file=@/opt/xishujuce/data/testcases/$f" $BASE/api/datasources)
  echo "  $f -> $code"
done

IDS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"] in ("t10_orders.csv", "t11_customers.csv")]
print(" ".join(i["id"] for i in hit[-2:]))
')
echo "合并: $IDS"
BODY=$(python3 -c "
import json, sys
print(json.dumps({'ids': sys.argv[1].split()}))
" "$IDS")
MERGED=$(curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "$BODY" $BASE/api/datasources/combine | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("id",""))')
echo "合并数据源: $MERGED"
[ -z "$MERGED" ] && exit 1

ask() {
  echo "### $1"
  curl -s -N --max-time 120 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$MERGED\",\"question\":\"$1\"}" $BASE/api/chat \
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
print("  状态:", data.get("status"), "| 行数:", data.get("row_count"))
if data.get("sql"):
    print("  SQL:", data["sql"][:220])
print("  回答:", (data.get("explanation") or "").replace("\n", " ")[:130])
'
}

ask "各城市的订单金额合计"
ask "金卡会员的订单总金额是多少"
ask "各会员等级的订单数量"
