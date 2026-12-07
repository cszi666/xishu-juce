# -*- coding: utf-8 -*-
"""从国内镜像下载 wheel 并解压到指定 site-packages（绕开 pip 的临时目录问题）。

    python scripts/fetch_wheel.py <site-packages> <镜像 simple 首页> <包名> [<包名> ...]
    python scripts/fetch_wheel.py .venv\\Lib\\site-packages https://pypi.tuna.tsinghua.edu.cn/simple duckdb sqlglot

只做三件事：抓 simple 页面拿链接 → 流式下载 → 解压。不碰系统目录，不写临时文件。
"""
from __future__ import annotations

import html
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
WHEEL_DIR = ROOT / "wheels"
UA = {"User-Agent": "sqlens-setup/0.1"}
MIRRORS = [
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://mirrors.aliyun.com/pypi/simple",
    "https://pypi.org/simple",
]


def pick_link(pkg: str, index: str) -> tuple[str, str]:
    url = f"{index.rstrip('/')}/{pkg}/"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as resp:
        body = resp.read().decode("utf-8", "ignore")
    links = re.findall(r'href="([^"]+\.whl)(?:#[^"]*)?"', body)
    candidates = []
    for href in links:
        name = href.split("/")[-1].split("#")[0]
        if "win_amd64" in name and ("cp312" in name or "abi3" in name):
            candidates.append((0, name, href))
        elif "py3-none-any" in name:
            candidates.append((1, name, href))
    if not candidates:
        raise SystemExit(f"{pkg}: 在 {index} 上没找到可用 wheel")
    candidates.sort(key=lambda x: (x[0], _version_key(x[1])))
    rank = candidates[0][0]
    same_rank = [c for c in candidates if c[0] == rank]
    _, name, href = max(same_rank, key=lambda c: _version_key(c[1]))
    href = urljoin(url, href)
    return name, href


def _version_key(name: str) -> tuple:
    m = re.search(r"-(\d+(?:\.\d+)*)-", name)
    if not m:
        return (0,)
    return tuple(int(p) for p in m.group(1).split("."))


def download(url: str, dest: Path, budget_s: int = 240) -> None:
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"  已存在：{dest.name}")
        return
    part = dest.with_suffix(".part")
    started = time.perf_counter()
    got = 0
    last_report = 0.0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as resp, \
                open(part, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or 0)
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                got += len(chunk)
                now = time.perf_counter()
                if now - last_report > 3:
                    last_report = now
                    speed = got / 1048576 / max(now - started, 0.1)
                    pct = f"{got/total*100:5.1f}%" if total else "  ?  "
                    print(f"  {got/1048576:6.2f} MB  {pct}  {speed:5.2f} MB/s")
                if now - started > budget_s:
                    raise TimeoutError(f"超过 {budget_s}s，已下载 {got/1048576:.1f} MB")
        part.replace(dest)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    print(f"  完成：{dest.name} {got/1048576:.1f} MB / {time.perf_counter()-started:.1f}s")


def install(wheel: Path, site: Path) -> int:
    count = 0
    with zipfile.ZipFile(wheel) as zf:
        for member in zf.infolist():
            target = site / member.filename
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as dst:
                dst.write(src.read())
            count += 1
    return count


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    site = Path(sys.argv[1])
    index = sys.argv[2]
    site.mkdir(parents=True, exist_ok=True)
    WHEEL_DIR.mkdir(parents=True, exist_ok=True)

    for pkg in sys.argv[3:]:
        last_err = None
        for idx in [index] + [m for m in MIRRORS if m != index]:
            try:
                name, href = pick_link(pkg, idx)
                print(f"{pkg} <- {idx}\n  {name}\n  {href}")
                dest = WHEEL_DIR / name
                download(href, dest)
                n = install(dest, site)
                print(f"  已解压 {n} 个文件到 {site}")
                last_err = None
                break
            except (urllib.error.URLError, TimeoutError, OSError, SystemExit) as exc:
                print(f"  失败（{idx}）：{type(exc).__name__}: {str(exc)[:120]}")
                last_err = exc
        if last_err is not None:
            print(f"!! {pkg} 所有源都失败")


if __name__ == "__main__":
    main()
