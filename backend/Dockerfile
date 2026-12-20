FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /usr/local/bin/uv
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system -r requirements.txt && uv pip check --system && python -c "from uvicorn.workers import UvicornWorker"
RUN useradd -m -u 10002 api && mkdir /data && chown api /data
COPY . .
USER api
CMD ["sh","-ec","alembic upgrade head && exec gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w ${WEB_CONCURRENCY:-2} -b 0.0.0.0:8000"]
