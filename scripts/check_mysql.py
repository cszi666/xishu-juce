# -*- coding: utf-8 -*-
"""MySQL 元数据库自检：读 .env 里的 DSN，验证连接、建表与读写，全程不打印密码。

    python scripts/check_mysql.py

输出示例：
    DSN      : mysql://sqlens:***@127.0.0.1:3306/sqlens
    连接      : 成功（MySQL 8.0.44, 用户 sqlens@localhost）
    表        : datasource, trace, eval_run
    写入测试  : 成功（已回滚）
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402


def mask(dsn: str) -> str:
    u = urlparse(dsn)
    host = u.hostname or "?"
    port = u.port or 3306
    db = (u.path or "/?").lstrip("/")
    return f"mysql://{u.username or '?'}:***@{host}:{port}/{db}"


def main() -> int:
    s = get_settings()
    dsn = (s.meta_dsn or "").strip()
    if not dsn.startswith("mysql"):
        print("当前没有配置 MySQL：SQLENS_META_DSN 为空，正在使用 SQLite。")
        print("如果这是有意的，就不用管；要切 MySQL 请先在 .env 里配置 DSN。")
        return 0

    print(f"DSN      : {mask(dsn)}")
    try:
        import pymysql
    except ImportError:
        print("缺少 pymysql，请先安装（scripts/fetch_wheel.py 可以从镜像装）。")
        return 2

    u = urlparse(dsn)
    db = (u.path or "/sqlens").lstrip("/")
    try:
        conn = pymysql.connect(host=u.hostname or "127.0.0.1", port=u.port or 3306,
                               user=u.username, password=u.password or "",
                               database=db, charset="utf8mb4", autocommit=True,
                               connect_timeout=5)
    except Exception as exc:  # noqa: BLE001
        print(f"连接失败  : {exc}")
        print("\n常见原因：")
        print("  1) 账号没建成功，或建的时候用了 CREATE USER IF NOT EXISTS（已有账号不会改密码）")
        print("  2) 主机不匹配：'sqlens'@'localhost' 与 'sqlens'@'127.0.0.1' 是两个不同账号")
        print("  3) 密码里有 @ : # 等字符，写在 DSN 里需要 URL 编码（推荐换成字母数字）")
        print("  4) MySQL80 服务没启动：net start MySQL80")
        return 1

    with conn.cursor() as cur:
        cur.execute("select version(), current_user(), database()")
        version, user, cur_db = cur.fetchone()
        print(f"连接      : 成功（MySQL {version}，用户 {user}，库 {cur_db}）")
        cur.execute("show tables")
        tables = [list(r.values())[0] for r in cur.fetchall()]
        print(f"表        : {', '.join(tables) if tables else '（空，需要执行 deploy/mysql/schema.sql）'}")

    # 写入测试：建一张临时表再删掉，不碰业务数据
    try:
        with conn.cursor() as cur:
            cur.execute("create table if not exists _sqlens_probe (id int primary key)")
            cur.execute("insert into _sqlens_probe (id) values (1)")
            cur.execute("select count(*) from _sqlens_probe")
            print(f"写入测试  : 成功（临时表计数 {cur.fetchone()[0]}）")
            cur.execute("drop table _sqlens_probe")
        print("清理      : 已删除临时表")
    except Exception as exc:  # noqa: BLE001
        print(f"写入测试  : 失败（{exc}）—— 账号可能只有 SELECT 权限")
        conn.close()
        return 1

    conn.close()
    print("\n结论：DSN 可用，重启服务后 /api/health 的 meta_backend 应为 mysql。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
