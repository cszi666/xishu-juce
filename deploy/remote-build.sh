#!/usr/bin/env bash
# 服务器端构建脚本：通过 ssh 'bash -s' 管道执行，日志落 /var/log/sqlens-deploy.log
set -uo pipefail

# 国内 ECS：用阿里云 pypi 镜像（实测 1.7s vs 清华 4.9s）
export PIP_INDEX_URL="${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}"

LOG=/var/log/sqlens-deploy.log
mkdir -p "$(dirname "$LOG")"
touch "$LOG"

{
  echo "=== $(date '+%F %T') 开始构建 ==="
  cd /opt/xishujuce/deploy || exit 1

  echo "--- docker 版本 ---"
  docker --version
  docker compose version 2>&1 | head -1

  echo "--- 拉取基础镜像（带超时）---"
  for img in mysql:8.0 nginx:1.27-alpine python:3.12-slim; do
    echo "  pulling $img"
    timeout 300 docker pull "$img" 2>&1 | tail -2 || echo "  !! $img 拉取失败或超时"
  done

  echo "--- 构建并启动 ---"
  docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
  rc=$?
  echo "--- compose 退出码: $rc ---"
  docker compose --env-file .env.prod -f docker-compose.prod.yml ps
  exit $rc
} 2>&1 | tee -a "$LOG"
