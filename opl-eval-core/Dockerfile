FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    EVAL_REGISTRY_PATH=/etc/opl-eval/registry.json \
    EVAL_DATA_ROOT=/srv/opl-eval/data \
    EVAL_ADMIN_TOKENS_DIR=/etc/opl-eval/admin-tokens \
    EVAL_COOKIE_SECURE=1

RUN groupadd -g 1000 evalcore && useradd -u 1000 -g 1000 -m -s /usr/sbin/nologin evalcore

WORKDIR /app
COPY pyproject.toml README.md /app/
COPY opl-eval-core /app/opl-eval-core
COPY opl-eval-agent /app/opl-eval-agent

RUN pip install --no-cache-dir /app

USER 1000:1000
EXPOSE 8000

CMD ["uvicorn", "opl_eval_core.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
