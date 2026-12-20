# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp UV_PYTHON_DOWNLOADS=never
ARG TORCH_VERSION=2.8.0
ARG VISION_VERSION=0.23.0
ARG TORCH_BACKEND=cpu
COPY runtime.txt /opt/runtime.txt
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system --only-binary :all: \
    --index "https://download.pytorch.org/whl/${TORCH_BACKEND}" \
    "torch==${TORCH_VERSION}+${TORCH_BACKEND}" "torchvision==${VISION_VERSION}+${TORCH_BACKEND}" -r /opt/runtime.txt && \
    uv pip check --system && uv pip freeze --system > /opt/runtime.lock
COPY verify.py /opt/verify.py
RUN python /opt/verify.py cpu
USER 10001:10001
WORKDIR /tmp
CMD ["python", "/job/harness.py"]

FROM base AS fingerprint
COPY tensor.py /opt/tensor.py
ENTRYPOINT ["python","-I","/opt/tensor.py"]
CMD []

FROM base AS evaluation
COPY install.py /opt/install.py
