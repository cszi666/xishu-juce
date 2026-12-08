# 部署记录（2026-12-08 完成）

## 结果

**公网可访问：<http://47.107.180.90/>**

| 项 | 值 |
|---|---|
| 实例 | `i-wz90xa507bmwm325h7bd`，ecs.e-c1m2.large（2 核 4 GiB） |
| 地域 / 镜像 | 华南1（深圳）/ Ubuntu 22.04.5 LTS |
| 运行方式 | Docker Compose 三容器：app（FastAPI）+ mysql 8.0 + nginx |
| 模型 | `deepseek-flash`（live，真实调用） |
| 元数据库 | MySQL（`meta_backend: mysql`） |
| 鉴权 | 开启（`auth: true`），令牌在服务器 `.env.prod` |
| 验收 | **11 项全部通过** |

## 访问令牌

不写在文档里，需要时在服务器上读：

```bash
grep '^SQLENS_API_TOKEN=' /opt/xishujuce/deploy/.env.prod
```

首次打开网页会提示输入一次，之后存在浏览器本地。

## 验收结果（deploy/verify-deploy.sh）

| # | 检查 | 结果 |
|---|---|---|
| 1 | `/api/health` 返回 ok / mysql / auth | 通过 |
| 2 | 无令牌访问接口 | 401 |
| 3 | 带令牌访问接口 | 200 |
| 4 | 上传 5000 行 CSV | 剖析 8 个字段 |
| 5 | 中文问数（SSE） | 5 行 + 图表 + 验证层结果 |
| 6 | 统计分析（方差分析） | p=0.9871，η²=0.0001 |
| 7 | MySQL 落库 | datasource 3 行 / trace 3 行 |

## 部署过程中遇到并解决的问题（可复用）

### 1. Docker Hub 在阿里云连不上

`registry-1.docker.io` 超时。解决：写 `/etc/docker/daemon.json` 配镜像加速
（`docker.m.daocloud.io`、`docker.1ms.run`），`systemctl restart docker` 后正常拉取。
脚本：[deploy/setup-registry-mirror.sh](<../deploy/setup-registry-mirror.sh>)。

### 2. buildkit 里 pip 下载大包卡死

宿主机 curl 同一文件能到 1.2 MB/s，容器里 `pip download` 却在 duckdb / numpy 上停住。
解决：**宿主机用 curl 预下载 wheel 到 `wheels/`**，Dockerfile 里检测到 `.whl` 就离线安装
（`pip install --no-index --find-links /wheels`）。
脚本：[deploy/fetch-wheels-curl.sh](<../deploy/fetch-wheels-curl.sh>)。

### 3. requirements.txt 缺包（真实 bug）

本地能跑是因为这些包来自 conda 环境，`requirements.txt` 里没有；容器里必然崩：

```
ModuleNotFoundError: No module named 'numpy'      → 补 numpy pandas scipy statsmodels
ModuleNotFoundError: No module named 'pymysql'    → 补 PyMySQL
```

已修复并写入 requirements.txt。**教训：本地能跑 ≠ 能部署，必须用干净环境验证一次。**

### 4. 实例停机导致公网 IP 失效

中途实例被停止（节省停机模式会释放 IP），SSH 与 80/443 全部超时。重新启动后 IP 恰好相同，
但这不是必然。**部署期间不要停机。**

## 运维命令

```bash
cd /opt/xishujuce/deploy
docker compose --env-file .env.prod -f docker-compose.prod.yml ps     # 状态
docker compose --env-file .env.prod -f docker-compose.prod.yml logs -f app   # 日志
sudo bash backup.sh                                                   # 备份 MySQL + data
sudo bash verify-deploy.sh                                            # 跑验收
```

## 待办

- [ ] 明天看一次费用中心账单，确认 300 元券在按量账单上是否抵扣
- [ ] 答辩前把安全组 22 端口收紧到自己 IP
- [ ] 答辩前建一个 `sqlens-demo` key 专供演示机
- [ ] 如需 HTTPS：在 nginx 配置里加证书（443 已放行）
