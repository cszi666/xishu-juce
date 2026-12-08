#!/usr/bin/env bash
# 生成 deploy/.env.prod（随机令牌与数据库密码，只在本机生成，不经过网络传输）
# 用法：sudo bash gen-env.sh [--force]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [ -f .env.prod ] && [ "${1:-}" != "--force" ]; then
  echo ".env.prod 已存在，跳过（要覆盖请加 --force）"
  exit 0
fi

TOKEN=$(openssl rand -hex 16)
DBPASS=$(openssl rand -hex 12)
ROOTPASS=$(openssl rand -hex 12)

cat > .env.prod <<EOF
# 析数俱测 生产配置（由 gen-env.sh 生成，权限 600）
# 第一行必须是注释：防止 BOM 导致首个键失效
SQLENS_API_TOKEN=$TOKEN
SQLENS_META_DSN=mysql://sqlens:$DBPASS@mysql:3306/sqlens
MYSQL_ROOT_PASSWORD=$ROOTPASS
MYSQL_DATABASE=sqlens
MYSQL_USER=sqlens
MYSQL_PASSWORD=$DBPASS
SQLENS_LLM_MODE=mock
SQLENS_LLM_BASE_URL=https://api.deepseek.com/v1
SQLENS_LLM_API_KEY=
SQLENS_LLM_MODEL=deepseek-flash
SQLENS_MAX_ROWS=500
SQLENS_QUERY_TIMEOUT_S=8
SQLENS_MEMORY_LIMIT=1GB
SQLENS_THREADS=2
SQLENS_MAX_REPAIR_ATTEMPTS=2
EOF

chmod 600 .env.prod
echo "已生成 .env.prod（令牌与密码为随机值，未输出到屏幕）"
echo "查看访问令牌：sudo grep '^SQLENS_API_TOKEN=' .env.prod"
