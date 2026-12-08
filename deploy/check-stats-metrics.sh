#!/usr/bin/env bash
# 验证：统计结果转对话时只带数值指标，不带 id/名称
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
DETAIL=$(curl -s -H "$AUTH" $BASE/api/datasources/$DS)
TABLE=$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d['tables'][0]['name'])" "$DETAIL")
echo "数据源=$DS 表=$TABLE"

BODY=$(python3 -c "
import json,sys
print(json.dumps({'datasource_id': sys.argv[1], 'table': sys.argv[2], 'value_col': '金额', 'group_col': '渠道'}))
" "$DS" "$TABLE")
echo "--- 统计接口原始返回（应含 id/name 等元信息）:"
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "$BODY" $BASE/api/stats/anova | python3 -c "
import sys, json
d = json.load(sys.stdin)
print('  字段:', ', '.join(list(d)[:10]))
print('  summary:', (d.get('summary_cn') or '')[:80])
"

echo "--- 模拟前端拼出的提问（只含数值指标）:"
python3 - <<'PY'
import json, subprocess, urllib.request
base = "http://127.0.0.1"
token = open('/opt/xishujuce/deploy/.env.prod').read().split('SQLENS_API_TOKEN=')[1].split('\n')[0].strip()

def call(path, data=None):
    req = urllib.request.Request(base + path, data=data, method="POST" if data else "GET")
    req.add_header("Authorization", "Bearer " + token)
    if data:
        req.add_header("Content-Type", "application/json")
    return json.load(urllib.request.urlopen(req, timeout=60))

items = call("/api/datasources")["items"]
ds = next((i for i in items if i["name"].startswith("t1_")), items[0])
detail = call(f"/api/datasources/{ds['id']}")
table = detail["tables"][0]["name"]
stats = call("/api/stats/anova", json.dumps({
    "datasource_id": ds["id"], "table": table, "value_col": "金额", "group_col": "渠道"}).encode())

# 模拟前端过滤：只保留数值型指标
skip = {"id", "datasource_id", "name", "filename", "table", "value_col", "group_col",
        "chart", "summary_cn", "warnings", "kind", "groups", "columns", "coefs", "table_2x2"}
metrics = []
for k, v in stats.items():
    if k in skip or isinstance(v, (dict, list)):
        continue
    s = str(v).strip()
    if s[:1].isdigit() or s[:1] in "-+":
        metrics.append(f"{k}={s}")
q = "【统计分析】方差分析：" + stats.get("summary_cn", "") + "；关键指标：" + "，".join(metrics[:6])
print("  提问:", q[:220])

out = call("/api/chat", json.dumps({"datasource_id": ds["id"], "question": q}).encode())
print("  返回类型:", type(out).__name__)
PY
