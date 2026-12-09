#!/usr/bin/env bash
# 验证：任意数据源都能生成用例并跑出非零评测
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

echo "=== 生成用例前 ==="
curl -s -H "$AUTH" "$BASE/api/eval/cases?datasource_id=$DS" | python3 -c '
import sys, json
d = json.load(sys.stdin)
print("  内置:", d["builtin"], "| 生成:", d["generated"], "| 合计:", d["total"])'

echo "=== 直接跑评测（应被拦）==="
curl -s -o /tmp/e0.json -w '  http=%{http_code}\n' -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\"}" $BASE/api/eval/run
head -c 150 /tmp/e0.json; echo

echo "=== 生成用例 ==="
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\",\"limit\":20}" $BASE/api/eval/autogen \
| python3 -c '
import sys, json
d = json.load(sys.stdin)
print("  生成:", d.get("generated"), "| 分组:", d.get("groups"))
for s in d.get("sample", [])[:3]:
    print("   -", s["question"])
'

echo "=== 跑评测 ==="
bash /opt/xishujuce/deploy/run-eval.sh 关联 2>&1 | tail -10
