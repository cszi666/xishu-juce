# 部署包说明

目标：拿到 2 核 4G 的 Ubuntu 22.04 服务器后，**四条命令**跑起来。

```
服务器
├─ deploy/
│  ├─ install.sh              初始化（装 Docker / Compose / 时区）
│  ├─ deploy.sh               构建 + 启动 + 健康检查（幂等，可反复跑）
│  ├─ backup.sh               备份 MySQL + data 目录
│  ├─ docker-compose.prod.yml app + mysql + nginx 三个容器
│  ├─ nginx/nginx.conf        反代（关键：/api/chat 关缓冲）
│  └─ .env.prod.example       生产配置模板
└─ Dockerfile                 应用镜像（单 worker，SSE）
```

## 一、把代码放到服务器

**方案 A：git clone（推荐，仓库只有几百 KB）**

```bash
sudo mkdir -p /opt && cd /opt
sudo git clone https://github.com/cszi666/xishu-juce.git xishujuce
```

从国内机房访问 GitHub 可能较慢；若超时用方案 B。

**方案 B：本地打包再上传**

```powershell
# 在你自己的 Windows 上执行（排除 .venv 与 data）
cd "D:\DeepSeek Harness\GZQ1"
tar --exclude=sqlens/.venv --exclude=sqlens/data --exclude=sqlens/.testdata -czf sqlens.tar.gz sqlens
scp -i "C:\Users\cszi\.ssh\你的密钥.pem" sqlens.tar.gz root@服务器IP:/opt/
```

```bash
# 服务器上
cd /opt && tar -xzf sqlens.tar.gz && mv sqlens xishujuce
```

> **登录用户名不一定是 root。** 阿里云较新的 Ubuntu 22.04 公共镜像支持 `ecs-user` 作为默认用户，
> 用密钥登录时可能是 `ssh -i key.pem ecs-user@IP`；进去后 `sudo -i` 即可拿到 root。
> 如果 `root@` 报 `Permission denied (publickey)`，换成 `ecs-user@` 再试，不要急着改 sshd 配置。
## 二、初始化与配置

```bash
cd /opt/xishujuce
sudo bash deploy/install.sh          # 装 Docker、时区、自检

cd deploy
cp .env.prod.example .env.prod
# 生成两个随机密码/令牌（复制输出填进 .env.prod）
openssl rand -hex 16                 # SQLENS_API_TOKEN
openssl rand -hex 12                 # MYSQL_ROOT_PASSWORD / MYSQL_PASSWORD
nano .env.prod
```

必须改的四项：

| 键 | 说明 |
|---|---|
| `SQLENS_API_TOKEN` | 前端登录用的令牌，32 位随机串 |
| `MYSQL_ROOT_PASSWORD` | MySQL root 密码 |
| `MYSQL_PASSWORD` | 应用账号密码（与 DSN 里的一致） |
| `SQLENS_LLM_API_KEY` | 模型 key；填完把 `SQLENS_LLM_MODE` 改成 `live` |

## 三、启动

```bash
sudo bash deploy.sh
```

看到 `服务已就绪` 与 `访问地址：http://IP/` 即成功。
首次打开网页会提示输入访问令牌，就是 `SQLENS_API_TOKEN`。

## 四、验收清单（照着勾）

| # | 检查 | 期望 |
|---|---|---|
| 1 | `curl -s http://IP/api/health` | `{"status":"ok","meta_backend":"mysql",...}` |
| 2 | 浏览器打开 `http://IP/` | 页面加载，左上角状态点显示模型模式 |
| 3 | 上传 `data/demo/sales.csv` | 剖析出 8 个字段 |
| 4 | 问「按区域统计销售金额」 | 返回 5 行 + 柱状图 + SQL |
| 5 | 打开「统计分析」→ 方差分析 | 返回 p 值与箱线图 |
| 6 | `/api/health` 带错 token | 401 |
| 7 | 重启服务器后重访 | 数据仍在（数据卷生效） |

## 五、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `curl` 返回 502 | app 容器没起来 | `docker compose -f docker-compose.prod.yml logs app` |
| 页面能开但问答卡住 | Nginx 缓冲了 SSE | 确认 `proxy_buffering off` 生效，`nginx -T \| grep buffering` |
| 上传后 500 | 数据目录权限 | `chown -R 1000:1000 data` 后重启 |
| 登录一直 401 | `.env.prod` 首行有 BOM 或改完没重建 | 首行必须是注释；`docker compose up -d --force-recreate app` |
| 内存告警 | MySQL + 应用超 4G | 把 `SQLENS_MEMORY_LIMIT` 调到 `512MB` |
