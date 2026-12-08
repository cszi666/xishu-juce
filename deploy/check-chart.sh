#!/usr/bin/env bash
# 检查问答是否仍返回图表配置
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
DS=$(curl -s -H "Authorization: Bearer $TOKEN" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("t1_")]
print((hit or items)[0]["id"])
')
echo "数据源: $DS"
for q in "各区域的金额" "各渠道的金额，用柱状图展示"; do
  echo "### $q"
  curl -s -N --max-time 60 -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$q\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "done":
            d = evt["data"]
            print("  status=", d.get("status"), "rows=", d.get("row_count"))
            print("  chart=", json.dumps(d.get("chart"), ensure_ascii=False)[:260])
'
done
