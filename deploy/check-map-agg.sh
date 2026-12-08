#!/usr/bin/env bash
# 模拟前端地图聚合：城市 → 省份 → 求和
set -uo pipefail
BASE=http://127.0.0.1
ENV=/opt/xishujuce/deploy/.env.prod
TOKEN=$(grep '^SQLENS_API_TOKEN=' "$ENV" | cut -d= -f2)
AUTH="Authorization: Bearer $TOKEN"

DS=$(curl -s -H "$AUTH" $BASE/api/datasources | python3 -c '
import sys, json
items = json.load(sys.stdin)["items"]
hit = [i for i in items if i["name"].startswith("关联")]
print(hit[0]["id"] if hit else "")
')
echo "数据源: $DS"
[ -z "$DS" ] && exit 1

echo "=== 取数据（与前端拿到的一致）==="
curl -s -N --max-time 90 -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"datasource_id\":\"$DS\",\"question\":\"各城市的订单金额合计\"}" $BASE/api/chat \
| python3 -c '
import sys, json
CITY = {"北京":"北京","上海":"上海","天津":"天津","重庆":"重庆","广州":"广东","深圳":"广东","东莞":"广东",
        "佛山":"广东","珠海":"广东","杭州":"浙江","宁波":"浙江","温州":"浙江","南京":"江苏","苏州":"江苏",
        "无锡":"江苏","常州":"江苏","南通":"江苏","成都":"四川","武汉":"湖北","西安":"陕西","长沙":"湖南",
        "郑州":"河南","济南":"山东","青岛":"山东","烟台":"山东","合肥":"安徽","福州":"福建","厦门":"福建",
        "泉州":"福建","南昌":"江西","石家庄":"河北","唐山":"河北","太原":"山西","沈阳":"辽宁","大连":"辽宁",
        "长春":"吉林","哈尔滨":"黑龙江","昆明":"云南","贵阳":"贵州","南宁":"广西","桂林":"广西","海口":"海南",
        "三亚":"海南","兰州":"甘肃","西宁":"青海","银川":"宁夏","乌鲁木齐":"新疆","拉萨":"西藏","呼和浩特":"内蒙古"}
FULL = {"北京":"北京市","天津":"天津市","上海":"上海市","重庆":"重庆市","内蒙古":"内蒙古自治区",
        "广西":"广西壮族自治区","西藏":"西藏自治区","宁夏":"宁夏回族自治区","新疆":"新疆维吾尔自治区",
        "香港":"香港特别行政区","澳门":"澳门特别行政区","台湾":"台湾省"}
def norm(n):
    n = str(n or "").strip()
    if not n: return ""
    bare = n[:-1] if n.endswith("市") else n
    p = CITY.get(n) or CITY.get(bare)
    if p: return FULL.get(p, p + "省")
    if n in FULL: return FULL[n]
    return n if n.endswith(("省","自治区","特别行政区","市")) else n + "省"

data = None
for line in sys.stdin:
    if line.startswith("data: "):
        evt = json.loads(line[6:])
        if evt["event"] == "done":
            data = evt["data"]
if not data:
    print("  (无结果)"); raise SystemExit
cols = data["columns"]; rows = data["rows"]
xi = cols.index("城市") if "城市" in cols else 0
yi = 1
agg = {}
for r in rows:
    name = norm(r[xi]); raw = r[yi]
    v = None if raw in (None, "") else float(raw)
    if not name: continue
    if name in agg and agg[name] is not None and v is not None:
        agg[name] += v
    else:
        agg[name] = v
print("  城市行数:", len(rows))
for k, v in sorted(agg.items(), key=lambda kv: -(kv[1] or 0)):
    print(f"    {k}: {v}")
'
