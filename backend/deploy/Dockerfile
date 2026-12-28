# 智能闪卡系统 · AI 服务镜像（开发 C）
# 构建上下文为 backend 目录：
#   docker build -f deploy/Dockerfile -t smart-flashcard-ai:latest .

FROM python:3.12-slim

# 国内网络可覆盖为 https://pypi.tuna.tsinghua.edu.cn/simple
ARG PIP_INDEX_URL=https://pypi.org/simple

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    AI_DATABASE_URL=sqlite:////data/ai.sqlite3

WORKDIR /app

# 先装依赖，充分利用镜像层缓存
COPY app/ai/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --index-url "${PIP_INDEX_URL}" -r /tmp/requirements.txt

# 以非 root 用户运行，数据目录可写
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /nonexistent --shell /usr/sbin/nologin app \
    && mkdir -p /data \
    && chown -R app:app /data

COPY --chown=app:app app/ai /app/app/ai

USER app
EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/ai/health', timeout=3).status == 200 else 1)"

# 必须单进程：生成任务由进程内线程池执行并写回数据库
CMD ["uvicorn", "app.ai.standalone:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
