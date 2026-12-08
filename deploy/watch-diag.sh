#!/usr/bin/env bash
# 诊断：监视脚本为什么抓不到记录
set -uo pipefail

ENV=/opt/xishujuce/deploy/.env.prod
echo "env 存在: $([ -f "$ENV" ] && echo yes || echo no)"
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
echo "token 长度: ${#TOKEN}"

code=$(curl -s -o /tmp/wd.json -w '%{http_code}' --max-time 15 \
       -H "Authorization: Bearer $TOKEN" \
       "http://127.0.0.1/api/admin/overview?limit=3&days=1")
echo "http: $code"
echo "body 前 120 字: $(head -c 120 /tmp/wd.json)"

echo "--- 用 python 试解析 ---"
python3 - <<'PY'
import json
try:
    d = json.load(open('/tmp/wd.json'))
except Exception as exc:
    print("解析失败:", exc); raise SystemExit
print("keys:", list(d)[:5])
print("recent 条数:", len(d.get('recent') or []))
if d.get('recent'):
    print("最近一条:", d['recent'][0].get('question'), d['recent'][0].get('status'))
PY
