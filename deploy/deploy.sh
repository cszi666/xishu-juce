#!/usr/bin/env bash
# 析数俱测 · 一键部署 / 更新
# 用法：sudo bash deploy/deploy.sh
# 幂等：可以反复执行，等价于"拉最新代码 → 重建镜像 → 滚动重启 → 健康检查"
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if [ ! -f .env.prod ]; then
  echo "缺少 .env.prod。先执行：cp .env.prod.example .env.prod 然后填写密码与令牌。"
  exit 1
fi

if grep -q "CHANGE_ME" .env.prod; then
  echo "!! .env.prod 里还有 CHANGE_ME 占位符，请先改掉（密码与令牌不能留默认值）"
  exit 1
fi

if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
else
  DC="docker-compose"
fi

echo "== 构建并启动 =="
$DC --env-file .env.prod -f docker-compose.prod.yml up -d --build

echo "== 等待健康检查 =="
for i in $(seq 1 40); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/api/health || true)
  if [ "$code" = "200" ]; then
    echo "服务已就绪（第 ${i} 次探测）"
    break
  fi
  sleep 3
  if [ "$i" -eq 40 ]; then
    echo "!! 健康检查超时，查看日志：$DC --env-file .env.prod -f docker-compose.prod.yml logs --tail=80 app"
    exit 1
  fi
done

echo "== 当前状态 =="
curl -s http://127.0.0.1/api/health; echo
$DC --env-file .env.prod -f docker-compose.prod.yml ps

PUBLIC_IP=$(curl -s --max-time 5 https://api.ipify.org || echo "服务器公网IP")
cat <<EOF

访问地址：http://${PUBLIC_IP}/
首次打开会提示输入访问令牌，即 .env.prod 里的 SQLENS_API_TOKEN。

常用命令：
  查看日志   $DC -f docker-compose.prod.yml logs -f app
  重启应用   $DC --env-file .env.prod -f docker-compose.prod.yml restart app
  停止全部   $DC --env-file .env.prod -f docker-compose.prod.yml down
  备份数据   sudo bash backup.sh
EOF
