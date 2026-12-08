#!/usr/bin/env bash
# 析数俱测 · 备份（MySQL 元数据 + DuckDB 数据文件）
# 用法：sudo bash deploy/backup.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
else
  DC="docker-compose"
fi

STAMP=$(date +%Y%m%d-%H%M%S)
OUT="backups/${STAMP}"
mkdir -p "$OUT"

echo "== 1/2 导出 MySQL =="
# shellcheck disable=SC1091
set -a
. ./.env.prod
set +a
$DC -f docker-compose.prod.yml exec -T mysql \
  mysqldump -uroot -p"${MYSQL_ROOT_PASSWORD}" --single-transaction --databases "${MYSQL_DATABASE:-sqlens}" \
  | gzip > "$OUT/mysql.sql.gz"

echo "== 2/2 打包数据目录 =="
tar -czf "$OUT/data.tar.gz" -C .. data

echo "备份完成：$OUT"
ls -lh "$OUT"
echo "提示：只保留最近 7 份，可加进 crontab 每天凌晨执行。"
