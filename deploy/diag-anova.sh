#!/usr/bin/env bash
# 诊断：方差分析接口返回了什么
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
curl -s -o /tmp/anova.json -w 'anova http=%{http_code}\n' -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\",\"table\":\"t1_clean_small\",\"value_col\":\"金额\",\"group_col\":\"渠道\"}" \
  $BASE/api/stats/anova
head -c 400 /tmp/anova.json; echo
python3 - <<'PY'
import json
try:
    d = json.load(open('/tmp/anova.json'))
    print('keys:', list(d)[:8])
    print('summary:', (d.get('summary_cn') or '')[:200])
except Exception as exc:
    print('解析失败', exc)
PY
