# -*- coding: utf-8 -*-
"""pytest 配置：把数据目录指到工作区内的 .testdata，避免污染开发数据。

注意：不要用 tempfile.mkdtemp()。本机沙箱对系统临时目录下新建的子目录没有写权限，
会导致 PermissionError（pip 之前也是因为这个才"卡住"）。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEST_DATA = ROOT / ".testdata"
TEST_DATA.mkdir(parents=True, exist_ok=True)

os.environ["SQLENS_DATA_DIR"] = str(TEST_DATA)
os.environ["SQLENS_LLM_MODE"] = "mock"
os.environ.setdefault("SQLENS_QUERY_TIMEOUT_S", "5")
# 测试必须用 SQLite：否则会连上 .env 里的生产 MySQL，污染真实数据
os.environ["SQLENS_META_DSN"] = ""
os.environ["SQLENS_API_TOKEN"] = ""
os.environ["TMP"] = str(TEST_DATA / "tmp")
os.environ["TEMP"] = str(TEST_DATA / "tmp")
(TEST_DATA / "tmp").mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))
