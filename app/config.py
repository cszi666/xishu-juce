# -*- coding: utf-8 -*-
"""SQLens 配置：全部通过 SQLENS_ 前缀的环境变量或 .env 覆盖。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"), env_prefix="SQLENS_", extra="ignore"
    )

    # 运行
    data_dir: Path = BASE_DIR / "data"
    web_dir: Path = BASE_DIR / "web"
    eval_file: Path = BASE_DIR / "evalsets" / "demo_evalset.jsonl"
    log_level: str = "INFO"

    # 元数据库：留空用 SQLite；填 mysql://user:pass@127.0.0.1:3306/sqlens 则用本机 MySQL
    meta_dsn: str = ""

    # 接口鉴权：留空则不校验（仅限本地开发）；上公网必须设置
    api_token: str = ""

    # 登录账号（毕设演示用；上生产请换成密码哈希 + 会话令牌 + 过期）
    # 单 IP 每分钟最多请求数（防止误刷/爬虫）；0 表示不限
    rate_limit_per_min: int = 240

    admin_user: str = "admin"
    admin_password: str = "123"

    # LLM：mock 不需要任何密钥，适合离线开发与答辩兜底
    llm_mode: str = "mock"  # mock | live
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-flash"
    llm_temperature: float = 0.0
    llm_timeout_s: float = 45.0
    price_in_usd_per_mtok: float = 0.14
    price_out_usd_per_mtok: float = 0.28

    # 查询护栏
    max_rows: int = 500
    query_timeout_s: float = 8.0
    memory_limit: str = "1GB"
    threads: int = 2
    max_columns_profiled: int = 25

    # 生成策略
    max_repair_attempts: int = 2  # 首次生成之外，最多再纠错 2 次
    max_tables_in_prompt: int = 8
    daily_budget_usd: float = 1.0

    @property
    def ds_dir(self) -> Path:
        return self.data_dir / "datasources"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.ds_dir, self.upload_dir):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
