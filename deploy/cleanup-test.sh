#!/usr/bin/env bash
# 清理联调时产生的测试数据源（按名字精确匹配）
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

python3 - "$BASE" "$TOKEN" <<'PY'
import json, sys, urllib.request

base, token = sys.argv[1], sys.argv[2]

def call(path, method="GET"):
    req = urllib.request.Request(base + path, method=method)
    req.add_header("Authorization", "Bearer " + token)
    return json.load(urllib.request.urlopen(req, timeout=30))

items = call("/api/datasources")["items"]
targets = {"我的测试数据", "自己名字"}
hits = [i for i in items if i["name"] in targets]
print("待清理:", [i["name"] for i in hits])
for i in hits:
    try:
        call(f"/api/datasources/{i['id']}", "DELETE")
        print("  已删除", i["name"], i["id"])
    except Exception as exc:
        print("  删除失败", i["name"], exc)
print("剩余数据源:", len(call("/api/datasources")["items"]))
PY
