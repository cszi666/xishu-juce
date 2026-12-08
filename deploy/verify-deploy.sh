#!/usr/bin/env bash
# 部署验收：7 项检查，令牌不外泄，结果一次性打印
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"
PASS=0; FAIL=0
ok()   { echo "  [PASS] $1"; PASS=$((PASS+1)); }
bad()  { echo "  [FAIL] $1"; FAIL=$((FAIL+1)); }

echo "=== 1. 健康检查（无鉴权）==="
H=$(curl -s --max-time 6 $BASE/api/health)
echo "  $H"
echo "$H" | grep -q '"status":"ok"' && ok "health 200" || bad "health 异常"
echo "$H" | grep -q '"meta_backend":"mysql"' && ok "元数据库为 MySQL" || bad "元数据库不是 MySQL"
echo "$H" | grep -q '"auth":true' && ok "鉴权已开启" || bad "鉴权未开启"

echo "=== 2. 未授权请求应 401 ==="
C=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 $BASE/api/datasources)
[ "$C" = "401" ] && ok "无令牌返回 401" || bad "无令牌返回 $C（应为 401）"

echo "=== 3. 带令牌访问 ==="
C=$(curl -s -o /dev/null -w '%{http_code}' -H "$AUTH" --max-time 5 $BASE/api/datasources)
[ "$C" = "200" ] && ok "带令牌返回 200" || bad "带令牌返回 $C"

echo "=== 4. 上传演示数据 ==="
UP=$(curl -s -X POST -H "$AUTH" -F "file=@/opt/xishujuce/data/demo/sales.csv" --max-time 30 $BASE/api/datasources)
DS=$(echo "$UP" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d.get("id",""))' 2>/dev/null)
ROWS=$(echo "$UP" | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["tables"][0]["rows"] if d.get("tables") else 0)' 2>/dev/null)
[ -n "$DS" ] && ok "上传成功 ds=$DS rows=$ROWS" || { bad "上传失败：$(echo "$UP" | head -c 200)"; exit 1; }

echo "=== 5. 中文问数（SSE）==="
OUT=$(curl -s -N --max-time 60 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
      -d "{\"datasource_id\":\"$DS\",\"question\":\"按区域统计销售金额\"}" $BASE/api/chat)
echo "$OUT" | grep -q '"event": "done"' && ok "SSE 返回 done" || bad "SSE 未完成"
echo "$OUT" | grep -o '"row_count": [0-9]*' | head -1 | sed 's/^/  /'
echo "$OUT" | grep -q '"chart":' && ok "返回图表配置" || bad "无图表"
echo "$OUT" | grep -q '"verification":' && ok "带验证层结果" || bad "无验证层结果"

echo "=== 6. 统计分析 ==="
ST=$(curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' --max-time 30 \
     -d "{\"datasource_id\":\"$DS\",\"table\":\"sales\",\"value_col\":\"金额\",\"group_col\":\"区域\"}" \
     $BASE/api/stats/anova)
echo "$ST" | grep -q '"kind":"anova"' && ok "方差分析返回" || bad "方差分析失败"
echo "$ST" | python3 -c 'import sys,json; d=json.load(sys.stdin); print("  p =", round(d["p_value"],4), "| η² =", d["effect_size"])' 2>/dev/null

echo "=== 7. 数据落库（MySQL）==="

ROOTPW=$(grep '^MYSQL_ROOT_PASSWORD=' "$ENV" | cut -d= -f2)
CNT=$(docker exec xishujuce-mysql mysql -uroot -p"$ROOTPW" -N -e \
      "select concat((select count(*) from sqlens.datasource),'/',(select count(*) from sqlens.trace));" 2>/dev/null)
echo "  datasource/trace 行数 = ${CNT:-未知}"
[ -n "$CNT" ] && ok "MySQL 有数据" || bad "MySQL 查询失败"

echo
echo "=== 结果：$PASS 通过 / $FAIL 失败 ==="
[ "$FAIL" -eq 0 ] || exit 1
