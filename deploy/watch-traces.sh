#!/usr/bin/env bash
# 后台监视器：每 30 秒抓一次最近轨迹，只记新增的那些，写进 /var/log/sqlens-watch.log
# 用 setsid nohup 启动，退出用 pkill -f watch-traces
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
LOG=/var/log/sqlens-watch.log
STATE=/tmp/sqlens-watch.state

TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

echo $$ > /tmp/sqlens-watch.pid
touch "$LOG"
echo "# $(date '+%F %T') watch start" >> "$LOG"

last=""
[ -f "$STATE" ] && last=$(cat "$STATE")

while true; do
  body=$(curl -s --max-time 20 -H "$AUTH" \
    "$BASE/api/admin/overview?limit=30&days=1" 2>/dev/null)

  echo "$body" | python3 -c '
import sys, json, datetime
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
for r in reversed(d.get("recent") or []):
    ts = datetime.datetime.fromtimestamp(int(r["created_at"])).strftime("%H:%M:%S")
    q = (r.get("question") or "").replace("\n", " ")[:60]
    print(f'{ts}\t{r["trace_id"]}\t{r.get("status")}\t{r.get("latency_ms")}\t{q}')
' 2>/dev/null > /tmp/_watch_now.txt

  while IFS= read -r line; do
    tid=$(printf '%s' "$line" | cut -f2)
    [ -z "$tid" ] && continue
    grep -qF "$tid" "$LOG" && continue
    printf '%s\n' "$line" >> "$LOG"
  done < /tmp/_watch_now.txt

  sleep 30
done
