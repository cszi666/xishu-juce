#!/usr/bin/env bash
# 用法：bash run-eval.sh <数据源名前缀>
# 例：bash run-eval.sh sales    /    bash run-eval.sh tmall
set -uo pipefail

PREFIX=${1:?用法: run-eval.sh <数据源名前缀>}
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c "
import sys, json
items = json.load(sys.stdin)['items']
hit = [i for i in items if i['name'].startswith('$PREFIX')]
print((hit or items)[0]['id'] if hit else '')
")
if [ -z "$DS" ]; then echo "找不到 $PREFIX 开头的已上传数据源（评测需要数据源已上传）"; exit 1; fi
echo "数据源: $DS"

curl -s --max-time 900 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\"}" $BASE/api/eval/run > /tmp/eval.json

python3 - <<'PY'
import json, time, urllib.request

TOKEN = open('/opt/xishujuce/deploy/.env.prod').read().split('SQLENS_API_TOKEN=')[1].split('\n')[0].strip()

def get(path):
    req = urllib.request.Request('http://127.0.0.1' + path)
    req.add_header('Authorization', 'Bearer ' + TOKEN)
    return json.load(urllib.request.urlopen(req, timeout=30))

started = json.load(open('/tmp/eval.json'))
run_id = started.get('run_id')
print('run_id:', run_id)
r = None
for _ in range(120):
    rep = get('/api/eval/reports/latest')
    if rep.get('run_id') == run_id and rep.get('status') in {'done', 'failed'}:
        r = rep
        break
    time.sleep(5)
if r is None:
    print('评测超时未完成'); raise SystemExit(1)
if r.get('status') == 'failed':
    print('评测失败:', r.get('error')); raise SystemExit(1)

print(f"total={r['total']} passed={r['passed']} ex_rate={r['ex_rate']*100:.1f}% avg={r['avg_latency_ms']}ms")
for name, g in (r.get('groups') or {}).items():
    print(f"  {name:10} {g['passed']}/{g['total']}")
fails = r.get('failures') or []
print(f"失败 {len(fails)} 条：")
for f in fails[:8]:
    print('  -', f.get('question'), '|', (f.get('error') or '')[:60])
PY
