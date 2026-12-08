#!/usr/bin/env bash
# 把 /tmp/llm.env 里的模型配置合并进 .env.prod，并重建 app 容器
set -euo pipefail

ENV_FILE=/opt/xishujuce/deploy/.env.prod
SRC=/tmp/llm.env

[ -f "$SRC" ] || { echo "缺少 $SRC"; exit 1; }
[ -s "$SRC" ] || { echo "$SRC 为空，跳过"; exit 0; }

cp "$ENV_FILE" "${ENV_FILE}.bak"

# 删除旧的模型相关行，保留其它配置
grep -v -E '^SQLENS_(LLM_|PRICE_)' "$ENV_FILE" > "${ENV_FILE}.new" || true
# 追加新值
cat "$SRC" >> "${ENV_FILE}.new"
chmod 600 "${ENV_FILE}.new"
mv "${ENV_FILE}.new" "$ENV_FILE"

echo "已合并以下键（只显示键名）："
cut -d= -f1 "$SRC" | sed 's/^/  /'

cd /opt/xishujuce/deploy
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --force-recreate app >/dev/null 2>&1
sleep 6
echo "--- 健康检查 ---"
curl -s --max-time 8 http://127.0.0.1/api/health
echo
rm -f "$SRC"
