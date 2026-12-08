#!/usr/bin/env bash
# 在天猫数据上跑一次真实模型评测（60 条里与 tmall 相关的部分）
set -uo pipefail

BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
tmall = [i for i in items if i["name"].startswith("tmall")]
print((tmall or items)[0]["id"])
')
echo "数据源: $DS"
echo "开始评测（真实模型，约 1-3 分钟）…"
curl -s --max-time 900 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\"}" $BASE/api/eval/run > /tmp/eval.json

# 评测是后台任务：轮询报告直到 done / failed（最多 10 分钟）
python3 - <<'PY'
import json, time, urllib.request

def get(path):
    req = urllib.request.Request('http://127.0.0.1' + path)
    req.add_header('Authorization', 'Bearer ' + open('/opt/xishujuce/deploy/.env.prod').read().split('SQLENS_API_TOKEN=')[1].split('\n')[0].strip())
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
print("总用例:", r.get('total'), "| 通过:", r.get('passed'), "| 准确率:", round(r.get('accuracy', 0) * 100, 1), "%")
print("执行等价率:", r.get('exec_match_rate'), "| 平均耗时:", r.get('avg_latency_ms'), "ms")
groups = r.get('groups') or []
for g in groups:
    print(f"  {g.get('name','?'):12} {g.get('passed')}/{g.get('total')}  {round(g.get('rate',0)*100,1)}%")
fails = r.get('failures') or []
if fails:
    print("\n失败样例（前 6 条）：")
    for f in fails[:6]:
        print("  -", f.get('question'), "|", (f.get('reason') or '')[:80])
PY
