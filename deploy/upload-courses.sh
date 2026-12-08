#!/usr/bin/env bash
# 上传课程数据并跑评测（courses 8 条用例）
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

echo "=== 上传 courses.csv ==="
curl -s -o /tmp/cu.json -w 'upload=%{http_code}\n' -X POST -H "$AUTH" \
  -F "file=@/opt/xishujuce/data/demo/courses.csv" $BASE/api/datasources
python3 -c "
import json
d = json.load(open('/tmp/cu.json'))
print('  id:', d.get('id'), '| 表:', [t['name'] for t in d.get('tables', [])], '| 行:', d.get('tables', [{}])[0].get('rows'))
"

echo "=== 跑评测 ==="
bash /opt/xishujuce/deploy/run-eval.sh courses 2>&1 | tail -14
