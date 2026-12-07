# -*- coding: utf-8 -*-
"""初始化本机 MySQL 元数据库（自动建库建表），并做一次连通性自检。

先确保 MySQL80 服务已启动（需要管理员）：
    net start MySQL80

然后：
    python scripts/init_mysql.py --dsn "mysql://root:你的密码@127.0.0.1:3306/sqlens"
    python scripts/init_mysql.py --dsn "..." --write-env      # 顺便写进 .env

默认只建库建表；加 --seed-demo 会写入一条演示数据源记录，方便在 Navicat 里看到内容。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCHEMA = ROOT / "deploy" / "mysql" / "schema.sql"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="初始化 SQLens 的 MySQL 元数据库")
    p.add_argument("--dsn", required=True,
                   help="mysql://user:pass@host:3306/sqlens")
    p.add_argument("--write-env", action="store_true", help="把 DSN 写进 .env")
    p.add_argument("--seed-demo", action="store_true", help="写入一条演示数据源")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    try:
        import pymysql
    except ImportError:
        print("缺少 pymysql：python scripts/fetch_wheel.py .venv/Lib/site-packages "
              "https://pypi.tuna.tsinghua.edu.cn/simple pymysql")
        return 1

    u = urlparse(args.dsn)
    db = (u.path or "/sqlens").lstrip("/")
    host, port = u.hostname or "127.0.0.1", u.port or 3306
    user, pwd = u.username or "root", u.password or ""

    print(f"连接 {user}@{host}:{port} …")
    try:
        conn = pymysql.connect(host=host, port=port, user=user, password=pwd,
                               charset="utf8mb4", autocommit=True)
    except Exception as exc:  # noqa: BLE001
        print(f"连接失败：{exc}")
        print("请先以管理员身份运行：net start MySQL80")
        return 2

    with conn.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db}` "
                    "DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci")
        print(f"数据库 {db} 就绪")
        cur.execute(f"USE `{db}`")
        for stmt in SCHEMA.read_text(encoding="utf-8").split(";"):
            stmt = stmt.strip()
            if not stmt or stmt.upper().startswith("--"):
                continue
            cur.execute(stmt)
        cur.execute("SHOW TABLES")
        tables = [list(r.values())[0] for r in cur.fetchall()]
        print("已建表：", ", ".join(tables))

        if args.seed_demo:
            cur.execute(
                "INSERT INTO datasource (id,name,filename,db_path,profile_json,created_at) "
                "VALUES ('ds_demo000001','sales.csv','sales.csv','data/demo/sales.csv','{}',0) "
                "ON DUPLICATE KEY UPDATE name=VALUES(name)"
            )
            print("已写入演示数据源 ds_demo000001")

    conn.close()

    if args.write_env:
        env = ROOT / ".env"
        lines = []
        if env.exists():
            lines = [ln for ln in env.read_text(encoding="utf-8").splitlines()
                     if not ln.startswith("SQLENS_META_DSN=")]
        lines.append(f"SQLENS_META_DSN={args.dsn}")
        env.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"已写入 {env}")

    print("完成。下一步：重启服务，GET /api/health 里 meta_backend 应显示 mysql。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
