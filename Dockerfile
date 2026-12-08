FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLENS_DATA_DIR=/data

WORKDIR /app

COPY requirements.txt ./
# 国内构建可传 --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/
ARG PIP_INDEX_URL=
# wheels/ 里有预下载的 wheel 就离线安装（构建更稳、更快）；没有就回退到在线安装
COPY wheels/ /wheels/
RUN if ls /wheels/*.whl >/dev/null 2>&1; then \
      echo "离线安装：使用 /wheels 下的预下载 wheel"; \
      pip install --no-cache-dir --no-index --find-links /wheels -r requirements.txt; \
    else \
      echo "在线安装：从 ${PIP_INDEX_URL:-PyPI} 下载"; \
      pip install --no-cache-dir --timeout 60 --retries 3 ${PIP_INDEX_URL:+-i "$PIP_INDEX_URL"} -r requirements.txt; \
    fi

COPY app ./app
COPY web ./web
COPY evalsets ./evalsets

RUN mkdir -p /data/uploads /data/datasources
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
