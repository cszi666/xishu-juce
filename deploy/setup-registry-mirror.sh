#!/usr/bin/env bash
# 配置 Docker 镜像加速（国内 ECS 无法直连 Docker Hub）
set -euo pipefail

mkdir -p /etc/docker
cp -n /etc/docker/daemon.json /etc/docker/daemon.json.bak 2>/dev/null || true

cat > /etc/docker/daemon.json <<'JSON'
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.1ms.run"
  ],
  "log-driver": "json-file",
  "log-opts": { "max-size": "20m", "max-file": "3" }
}
JSON

systemctl daemon-reload
systemctl restart docker
sleep 3
echo "== 生效的镜像源 =="
docker info 2>/dev/null | grep -A3 "Registry Mirrors" || true

echo "== 拉取测试（nginx:alpine，最多 120s）=="
timeout 120 docker pull nginx:1.27-alpine 2>&1 | tail -4
