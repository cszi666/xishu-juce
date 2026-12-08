#!/usr/bin/env bash
# 用 curl 逐个下载 wheel（绕开 pip 在容器里的卡顿）
# 用法：bash fetch-wheels-curl.sh [包名==版本 ...]
set -uo pipefail

WHEELS=/opt/xishujuce/wheels
MIRROR=https://mirrors.aliyun.com/pypi/simple
mkdir -p "$WHEELS"

# 默认要补的科学计算依赖
PKGS=("$@")
if [ ${#PKGS[@]} -eq 0 ]; then
  PKGS=(numpy==2.0.1 pandas==3.0.2 scipy==1.17.1 statsmodels==0.14.6 patsy python-dateutil six tzdata)
fi

fetch_one() {
  local spec="$1" name ver page href url file
  name="${spec%%==*}"; ver=""
  [ "$spec" != "$name" ] && ver="${spec##*==}"
  page="$MIRROR/$name/"

  # 已经在 wheels 里就跳过
  if ls "$WHEELS"/${name//-/_}-*.whl >/dev/null 2>&1; then
    echo "  [skip] $name 已存在"; return 0
  fi

  html=$(curl -s --max-time 45 "$page") || { echo "  [fail] $name 页面超时"; return 1; }
  # 优先 cp312 + x86_64/abi3 的 manylinux wheel；其次纯 py3 wheel
  if [ -n "$ver" ]; then
    href=$(printf '%s' "$html" | grep -o "href=\"[^\"]*/${name}-${ver}-cp312[^\"]*manylinux[^\"]*x86_64[^\"]*\.whl" | head -1 | cut -d'"' -f2)
    [ -z "$href" ] && href=$(printf '%s' "$html" | grep -o "href=\"[^\"]*/${name}-${ver}-cp312-abi3[^\"]*\.whl" | head -1 | cut -d'"' -f2)
    [ -z "$href" ] && href=$(printf '%s' "$html" | grep -o "href=\"[^\"]*/${name}-${ver}-py3-none-any\.whl" | head -1 | cut -d'"' -f2)
  else
    href=$(printf '%s' "$html" | grep -o "href=\"[^\"]*/${name}-[^\"]*manylinux[^\"]*x86_64[^\"]*\.whl" | tail -1 | cut -d'"' -f2)
  fi
  [ -z "$href" ] && { echo "  [fail] $name $ver 没有匹配的 wheel"; return 1; }

  case "$href" in http*) url="$href" ;; *) url="$MIRROR/$name/$href" ;; esac
  url="${url%%#*}"
  file="$WHEELS/$(basename "$url")"
  echo "  -> $(basename "$url")"
  curl -s -o "$file" -w '     %{http_code} %{size_download}B %{time_total}s\n' --max-time 180 "$url" || return 1
  [ -s "$file" ] || { echo "     [fail] 空文件"; rm -f "$file"; return 1; }
}

for spec in "${PKGS[@]}"; do
  echo "== $spec =="
  fetch_one "$spec" || true
done

echo "== 汇总 =="
ls -1 "$WHEELS"/*.whl | wc -l
du -sh "$WHEELS"
ls -1 "$WHEELS" | grep -E 'numpy|scipy|pandas|statsmodels|patsy|dateutil|six|tzdata' || echo "(科学计算包仍缺失)"
