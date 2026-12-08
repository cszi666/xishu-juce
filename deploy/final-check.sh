#!/usr/bin/env bash
# 收尾验收：把这一轮改过的东西一次性全跑一遍
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"
JSON='Content-Type: application/json'
PASS=0; FAIL=0
ok()  { echo "  [PASS] $1"; PASS=$((PASS+1)); }
bad() { echo "  [FAIL] $1"; FAIL=$((FAIL+1)); }

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("t1_")]
print((hit or items)[0]["id"])
')

ask() {
  curl -s -N --max-time 120 -X POST -H "$AUTH" -H "$JSON" \
    -d "{\"datasource_id\":\"$DS\",\"question\":\"$1\"}" $BASE/api/chat \
  | python3 -c '
import sys, json
data = None
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "done":
            data = evt["data"]
print((data or {}).get("status", ""), "|", (data or {}).get("explanation", "")[:60])
'
}

echo "=== 1. 登录与鉴权 ==="
C=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$JSON" -d '{"username":"admin","password":"123"}' $BASE/api/auth/login)
[ "$C" = "200" ] && ok "登录 200" || bad "登录 $C"
C=$(curl -s -o /dev/null -w '%{http_code}' $BASE/api/datasources)
[ "$C" = "401" ] && ok "无令牌 401" || bad "无令牌 $C"

echo "=== 2. 基础问答 ==="
R=$(ask "各区域的金额")
echo "$R" | grep -q '^ok' && ok "分组聚合" || bad "分组聚合: $R"

echo "=== 3. 四种特殊问法 ==="
R=$(ask "这些数据代表什么"); echo "$R" | grep -q '^overview' && ok "概览" || bad "概览: $R"
R=$(ask "OK");              echo "$R" | grep -q '收到' && ok "应答 OK" || bad "应答 OK: $R"
R=$(ask "????????");        echo "$R" | grep -q '没看懂' && ok "乱码" || bad "乱码: $R"
R=$(ask "更改表中数据");     echo "$R" | grep -q '只读' && ok "写操作" || bad "写操作: $R"
R=$(ask "接下来数据会往哪走"); echo "$R" | grep -q '不预测未来' && ok "预测" || bad "预测: $R"
R=$(ask "和t8的区别");       echo "$R" | grep -q '一个数据源' && ok "跨源" || bad "跨源: $R"

echo "=== 4. 相对时间与追问 ==="
R=$(ask "近 30 天的金额");   echo "$R" | grep -qE '^ok|^suspect' && ok "近 30 天" || bad "近 30 天: $R"
ask "各渠道的金额" > /dev/null
R=$(ask "那用饼图呢");       echo "$R" | grep -qE '^ok|^suspect' && ok "追问换图" || bad "追问换图: $R"

echo "=== 5. 统计（含非参数） ==="
BODY=$(python3 - "$DS" <<'PY'
import json, sys
print(json.dumps({"datasource_id": sys.argv[1], "table": "t1_clean_small",
                  "value_col": "金额", "group_col": "渠道",
                  "group_a": "线上直营", "group_b": "线下门店"}))
PY
)
C=$(curl -s -o /tmp/mw.json -w '%{http_code}' -X POST -H "$AUTH" -H "$JSON" -d "$BODY" $BASE/api/stats/mannwhitney)
[ "$C" = "200" ] && ok "Mann-Whitney 200" || bad "Mann-Whitney $C"

echo "=== 6. 管理后台与评测 ==="
C=$(curl -s -o /tmp/ov.json -w '%{http_code}' -H "$AUTH" "$BASE/api/admin/overview?limit=5")
[ "$C" = "200" ] && ok "管理后台 200" || bad "管理后台 $C"
C=$(curl -s -o /tmp/ev.json -w '%{http_code}' -H "$AUTH" $BASE/api/eval/reports/latest)
[ "$C" = "200" ] && ok "评测报告 200" || bad "评测报告 $C"

echo
echo "=== 结果：$PASS 通过 / $FAIL 失败 ==="
