#!/usr/bin/env bash
# 后台监视器：每 30 秒抓一次最近轨迹，只记新增的那些，写进 /var/log/sqlens-watch.log
# 启动：setsid nohup bash /opt/xishujuce/deploy/watch-traces.sh >/dev/null 2>&1 < /dev/null &
# 停止：kill $(cat /tmp/sqlens-watch.pid)
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
LOG=/var/log/sqlens-watch.log

echo $$ > /tmp/sqlens-watch.pid
touch "$LOG"
echo "# $(date '+%F %T') watch start pid=$$" >> "$LOG"

TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

while true; do
  body=$(curl -s --max-time 20 -H "$AUTH" "$BASE/api/admin/overview?limit=40&days=1" 2>/dev/null)
  printf '%s' "$body" > /tmp/_watch_body.json

  python3 - <<'PY' > /tmp/_watch_now.txt 2>/dev/null
import json, datetime
try:
    d = json.load(open('/tmp/_watch_body.json'))
except Exception:
    raise SystemExit
for r in reversed(d.get('recent') or []):
    ts = datetime.datetime.fromtimestamp(int(r['created_at'])).strftime('%H:%M:%S')
    q = (r.get('question') or '').replace('\n', ' ')[:60]
    print(ts, r['trace_id'], r.get('status'), r.get('latency_ms'), q, sep='\t')
PY

  while IFS= read -r line; do
    tid=$(printf '%s' "$line" | cut -f2)
    [ -z "$tid" ] && continue
    if ! grep -qF "$tid" "$LOG"; then
      printf '%s\n' "$line" >> "$LOG"
    fi
  done < /tmp/_watch_now.txt

  sleep 30
done
