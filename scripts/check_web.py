# -*- coding: utf-8 -*-
"""前端静态检查：抽取内联脚本做语法校验，并确认关键结构存在。"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
html_path = ROOT / "web" / "index.html"
html = html_path.read_text(encoding="utf-8")

scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, re.S)
print(f"内联脚本块: {len(scripts)}，总行数: {len(html.splitlines())}")

code = "\n".join(scripts)
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
    fh.write(code)
    tmp = fh.name
result = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
print("node --check:", "OK" if result.returncode == 0 else "FAILED")
if result.returncode != 0:
    print(result.stderr[:600])
Path(tmp).unlink(missing_ok=True)

checks = {
    "apiFetch 定义": "function apiFetch" in code or "const apiFetch" in code,
    "统计面板容器": 'id="statsModal"' in html,
    "九个方法常量": "STATS_METHODS" in code,    "boxplot 渲染": "boxplot" in code,
    "scatter 渲染": "scatter" in code,
    "直方图渲染": "histogram" in code,
    "401 处理": "401" in code,
    "令牌键": "sqlens_token" in code,
    "ECharts 使用本地文件": "/vendor/echarts.min.js" in html,
    "无境外外链": "cdn.jsdelivr.net" not in html and "unpkg.com" not in html,
}
for name, ok in checks.items():
    print(('  [OK] ' if ok else '  [--] ') + name)

# 统计所有 fetch 调用的位置
for m in re.finditer(r"fetch\(", code):
    line = code[: m.start()].count("\n") + 1
    ctx = code.splitlines()[line - 1].strip()[:80]
    print(f"  fetch @ 内联脚本第 {line} 行: {ctx}")

sys.exit(0 if result.returncode == 0 and all(checks.values()) else 1)
