#!/usr/bin/env bash
# 在服务器上：清理重复数据源 → 上传天猫订单 → 用真实模型跑几个问题
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"
JSON='Content-Type: application/json'

echo "=== 1. 当前数据源 ==="
LIST=$(curl -s -H "$AUTH" $BASE/api/datasources)
echo "$LIST" | python3 -c '
import sys, json
d = json.load(sys.stdin)["items"]
for i in d: print("  ", i["id"], i["name"], [t["name"] for t in i["tables"]])
' 2>/dev/null

# 删除多余的 sales.csv（保留第一个）
echo "=== 2. 清理重复数据源 ==="
IDS=$(echo "$LIST" | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
sales = [i["id"] for i in items if i["name"] == "sales.csv"]
print(" ".join(sales[1:]))
' 2>/dev/null)
for id in $IDS; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -X DELETE -H "$AUTH" $BASE/api/datasources/$id)
  echo "  delete $id -> $code"
done

echo "=== 3. 上传天猫订单 ==="
UP=$(curl -s -X POST -H "$AUTH" -F "file=@/opt/xishujuce/data/demo/tmall.csv" --max-time 60 $BASE/api/datasources)
DS=$(echo "$UP" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("id",""))' 2>/dev/null)
echo "$UP" | python3 -c '
import sys, json
d = json.load(sys.stdin)
t = d["tables"][0]
print("  id =", d["id"], "| 表 =", t["name"], "| 行 =", t["rows"], "| 列 =", len(t["columns"]))
for c in t["columns"]:
    print(f"    {c[\"name\"]!r:22} {c[\"type\"]:8} 基数={c[\"distinct\"]}")
' 2>/dev/null
[ -z "$DS" ] && { echo "上传失败"; exit 1; }

ask() {
  local q="$1"
  echo "--- 问：$q"
  curl -s -N --max-time 90 -X POST -H "$AUTH" -H "$JSON" \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$q\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
q = None
for line in sys.stdin:
    if not line.startswith("data: "): continue
    evt = json.loads(line[6:])
    if evt["event"] == "done": q = evt["data"]
print("  SQL :", (q["sql"] or "")[:150] if q else "(无结果)")
if q:
    print("  行数:", q["row_count"], "| 图表:", (q["chart"] or {}).get("type"), "| 状态:", q.get("status"))
    print("  结论:", q["explanation"][:120].replace("\n", " "))
' 2>/dev/null
}

echo "=== 4. 真实数据问答 ==="
ask "一共有多少条订单"
ask "收货地址的订单数量分布"
ask "每月订单总金额的变化趋势"
ask "退款金额最高的前 5 个收货地址"

echo "=== 5. MySQL 落库 ==="
ROOTPW=$(grep '^MYSQL_ROOT_PASSWORD=' "$ENV" | cut -d= -f2)
docker exec xishujuce-mysql mysql -uroot -p"$ROOTPW" -N -e \
  "select concat('datasource=', (select count(*) from sqlens.datasource), ' trace=', (select count(*) from sqlens.trace));" 2>/dev/null
