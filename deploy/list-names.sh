#!/usr/bin/env bash
# 以 ASCII 安全方式打印数据源名称，检查是否有乱码
set -uo pipefail
BASE=http://127.0.0.1
TOKEN=$(grep '^SQLENS_API_TOKEN=' /opt/xishujuce/deploy/.env.prod | cut -d= -f2)
python3 - "$BASE" "$TOKEN" <<'PY'
import json, sys, urllib.request

base, token = sys.argv[1], sys.argv[2]
req = urllib.request.Request(base + "/api/datasources")
req.add_header("Authorization", "Bearer " + token)
items = json.load(urllib.request.urlopen(req, timeout=30))["items"]
for i in items:
    print(i["id"], repr(i["name"]))
PY
