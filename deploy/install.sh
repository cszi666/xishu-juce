#!/usr/bin/env bash
# 析数俱测 · 服务器初始化（Ubuntu 22.04 LTS）
# 用法：sudo bash deploy/install.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "请用 root 或 sudo 运行：sudo bash deploy/install.sh"
  exit 1
fi

echo "== 1/5 系统更新 =="
apt-get update -y
apt-get install -y ca-certificates curl git rsync unzip

echo "== 2/5 安装 Docker =="
if ! command -v docker >/dev/null 2>&1; then
  # 优先用发行版仓库，失败再退回官方脚本
  apt-get install -y docker.io || (curl -fsSL https://get.docker.com | sh)
fi
systemctl enable --now docker
docker --version

echo "== 3/5 安装 Compose =="
if docker compose version >/dev/null 2>&1; then
  docker compose version
elif apt-get install -y docker-compose-v2 >/dev/null 2>&1; then
  docker compose version
elif apt-get install -y docker-compose >/dev/null 2>&1; then
  docker-compose --version
  echo "注意：装的是 v1（docker-compose），deploy.sh 会自动兼容"
else
  echo "!! Compose 安装失败，请手动安装后重试"
  exit 1
fi

echo "== 4/5 时区与时间同步 =="
timedatectl set-timezone Asia/Shanghai || true
apt-get install -y chrony >/dev/null 2>&1 || true

echo "== 5/5 自检 =="
echo "内存：$(free -h | awk '/Mem:/{print $2}')  磁盘：$(df -h / | awk 'NR==2{print $4" 可用"}')"
echo "端口监听："
ss -lntp | grep -E ':(22|80|443)\b' || echo "  （只有 22 是正常的，80 要等容器起来）"

cat <<'EOF'

完成。接下来三步：

  1) 把代码放到 /opt/xishujuce（推荐 git clone，见 deploy/README.md）
  2) cd /opt/xishujuce/deploy && cp .env.prod.example .env.prod
     然后编辑 .env.prod：填 SQLENS_API_TOKEN、MYSQL_*_PASSWORD、模型 key
  3) sudo bash deploy.sh

提醒：安全组只放行 22/80/443，不要放行 8000。
EOF
