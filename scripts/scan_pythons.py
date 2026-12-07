# -*- coding: utf-8 -*-
"""盘点本机 Python 环境，并检查各自是否已装好 SQLens 需要的包。"""
import json
import os
import subprocess
import sys
from pathlib import Path

NEED = ["fastapi", "uvicorn", "duckdb", "sqlglot", "httpx", "pydantic_settings", "multipart", "pytest"]

CHECK = (
    "import importlib.util as u, json, sys;"
    f"mods={NEED!r};"
    "print(json.dumps({'py':sys.version.split()[0],'have':[m for m in mods if u.find_spec(m)],"
    "'missing':[m for m in mods if not u.find_spec(m)]}))"
)


def candidates() -> list[Path]:
    found: list[Path] = []
    # py launcher 注册的解释器
    try:
        out = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if ":" in line:
                p = line.split(":", 1)[1].strip()
                if p.lower().endswith("python.exe"):
                    found.append(Path(p))
    except Exception:
        pass
    roots = [
        Path(r"D:\Python"),
        Path(r"C:\Users\cszi\AppData\Local\Programs\Python"),
        Path(r"D:\Anaconda3"),
        Path(r"C:\Users\cszi\.virtualenvs"),
        Path(r"C:\Users\cszi\anaconda3\envs"),
        Path(r"C:\Users\cszi\miniconda3\envs"),
        Path(r"D:\Anaconda3\envs"),
    ]
    for root in roots:
        if not root.exists():
            continue
        patterns = ["*/python.exe", "*/*/python.exe", "*/*/*/python.exe", "*/*/*/*/python.exe"]
        for pat in patterns:
            try:
                for p in root.glob(pat):
                    if p.is_file():
                        found.append(p)
            except Exception:
                continue
    # 项目目录下的 .venv / venv
    for base in (Path("D:/DeepSeek Harness"), Path("D:/"), Path("C:/Users/cszi/Desktop")):
        if not base.exists():
            continue
        for pat in (".venv/Scripts/python.exe", "venv/Scripts/python.exe",
                    "*/.venv/Scripts/python.exe", "*/venv/Scripts/python.exe"):
            try:
                for p in base.glob(pat):
                    if p.is_file():
                        found.append(p)
            except Exception:
                continue
    uniq: dict[str, Path] = {}
    for p in found:
        try:
            uniq[str(p.resolve()).lower()] = p
        except Exception:
            uniq[str(p).lower()] = p
    return list(uniq.values())


def main() -> None:
    rows = []
    for py in candidates():
        try:
            proc = subprocess.run([str(py), "-c", CHECK], capture_output=True, text=True, timeout=25)
            if proc.returncode != 0:
                continue
            info = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception:
            continue
        rows.append({
            "python": str(py),
            "version": info["py"],
            "have": info["have"],
            "missing": info["missing"],
        })
    rows.sort(key=lambda r: (-len(r["have"]), r["python"]))
    print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
