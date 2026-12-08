# 部署进度记录（2026-12-08）

> 目的：服务器 IP 可能因为停机而改变，记录"已经做到哪一步"，换 IP 后不用重来。

## 服务器

| 项 | 值 |
|---|---|
| 实例 ID | `i-wz90xa507bmwm325h7bd` |
| 规格 | `ecs.e-c1m2.large`（2 核 4 GiB，按量 ¥0.25416/时） |
| 地域 | 华南1（深圳） |
| 镜像 | Ubuntu 22.04.5 LTS |
| 公网 IP | **47.107.180.90**（停机后会变，以控制台为准） |
| 系统盘 | ESSD Entry 40 GiB |
| 安全组 | 22 / 80 / 443 / ICMP（未开放 8000） |
| 登录 | 密钥 `C:\Users\cszi\Desktop\_sqlens-key.pem`，root 可登录 |
| 自动释放 | 2027-06-08 |

## 已完成（在服务器上）

| 步骤 | 状态 | 位置 |
|---|---|---|
| Docker 29.1.3 + Compose 2.40.3 | ✅ | 系统级 |
| 代码包（git archive，69 个文件） | ✅ | `/opt/xishujuce` |
| 演示数据 sales.csv / courses.csv | ✅ | `/opt/xishujuce/data/demo` |
| `.env.prod`（随机令牌 + 随机数据库密码，权限 600） | ✅ | `/opt/xishujuce/deploy/.env.prod` |
| 构建镜像 + 起容器 | ⏸ 未完成 | — |

## 未完成（当前阻塞）

服务器在 2026-12-08 16:40 之后**所有端口超时**（22/80/443 均不可达），判断为实例被停止或欠费停机，公网 IP 已释放。恢复后按下面执行。

## 恢复后的三条命令

```bash
# 1. 确认环境（换成新 IP）
ssh -i "C:\Users\cszi\Desktop\_sqlens-key.pem" root@<新IP> "uname -a; free -h | head -2; df -h / | tail -1"

# 2. 构建并启动（约 5 分钟，日志在 /var/log/sqlens-deploy.log）
ssh -i "C:\Users\cszi\Desktop\_sqlens-key.pem" root@<新IP> "bash /opt/xishujuce/deploy/remote-build.sh"

# 3. 查看结果
ssh -i "C:\Users\cszi\Desktop\_sqlens-key.pem" root@<新IP> \
  "curl -s http://127.0.0.1/api/health; echo; docker compose --env-file /opt/xishujuce/deploy/.env.prod -f /opt/xishujuce/deploy/docker-compose.prod.yml ps"
```

访问令牌不打印在对话里，需要时在服务器上读：

```bash
grep '^SQLENS_API_TOKEN=' /opt/xishujuce/deploy/.env.prod
```

## 验收清单（部署完成后逐项勾）

| # | 检查 | 期望 |
|---|---|---|
| 1 | `curl -s http://IP/api/health` | `{"status":"ok","meta_backend":"mysql","auth":true,...}` |
| 2 | 浏览器打开 `http://IP/` | 页面加载，提示输入令牌 |
| 3 | 输入令牌后上传 `sales.csv` | 剖析出 8 个字段 |
| 4 | 问「按区域统计销售金额」 | 5 行 + 柱状图 + SQL |
| 5 | 「统计分析」→ 方差分析 | p 值 + 箱线图 |
| 6 | 带错令牌请求 | 401 |
| 7 | 重启服务器后重访 | 数据仍在（数据卷生效） |

## 环境注意

- **不要在部署完成前开启节省停机模式并关机**：会释放公网 IP，地址失效。
- **22 端口暂保持全网开放**：换网络（热点/校园网）会把自己锁在外面。
- **接口令牌已启用**（`auth: true`）：首次打开页面会提示输入，值在 `.env.prod`。
- **模型仍是 mock**：接入 key 后改 `.env.prod` 里的 `SQLENS_LLM_MODE=live` 与 `SQLENS_LLM_API_KEY`，然后
  `docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --force-recreate app`。
