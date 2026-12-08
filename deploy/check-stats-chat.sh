#!/usr/bin/env bash
# 验证：统计结果转入对话后，模型用通俗语言解释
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

# 先按数据源里真实的表名/列名跑一次方差分析
BODY=$(python3 - "$BASE" "$TOKEN" "$DS" <<'PY'
import json, sys, urllib.request
base, token, ds_id = sys.argv[1], sys.argv[2], sys.argv[3]
req = urllib.request.Request(f"{base}/api/datasources/{ds_id}")
req.add_header("Authorization", "Bearer " + token)
d = json.load(urllib.request.urlopen(req, timeout=30))
table = d["tables"][0]
cols = [c["name"] for c in table["columns"]]
num = [c for c in cols if c in ("金额", "数量", "成绩")] or cols[-1:]
grp = [c for c in cols if c in ("渠道", "区域", "年级", "城市")] or cols[:1]
print(json.dumps({"datasource_id": ds_id, "table": table["name"],
                  "value_col": num[0], "group_col": grp[0]}))
PY
)
STATS=$(curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' -d "$BODY" $BASE/api/stats/anova)
SUMMARY=$(python3 -c "import json,sys; d=json.loads(sys.argv[1]); print(d.get('summary_cn',''))" "$STATS")
echo "统计结论: ${SUMMARY:0:120}"
echo

# 模拟前端"转入对话"：把【统计分析】+ 方法 + 结论发给 chat
Q="【统计分析】方差分析：$SUMMARY"
echo "### 转入对话后模型回答"
python3 - "$BASE" "$TOKEN" "$DS" "$Q" <<'PY'
import json, sys, urllib.request
base, token, ds, question = sys.argv[1:5]
body = json.dumps({"datasource_id": ds, "question": question}).encode()
req = urllib.request.Request(base + "/api/chat", data=body, method="POST")
req.add_header("Authorization", "Bearer " + token)
req.add_header("Content-Type", "application/json")
last = None
with urllib.request.urlopen(req, timeout=120) as resp:
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("data: "):
            evt = json.loads(line[6:])
            if evt["event"] == "done":
                last = evt["data"]
if not last:
    print("  (无结果)"); raise SystemExit
print("  状态:", last.get("status"), "| 行数:", last.get("row_count"))
print("  解释:", (last.get("explanation") or "").replace("\n", " "))
PY
