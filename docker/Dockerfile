# syntax=docker/dockerfile:1
# Build from the repo root: docker build -f docker/Dockerfile -t comfyui-custom .
# Folders git ignores (models, custom_nodes, user, ...) are not in the image; mount them under /app.

ARG CUDA_VERSION=13.1.0

FROM nvidia/cuda:${CUDA_VERSION}-devel-ubuntu24.04 AS build

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 python3.12-venv python3.12-dev build-essential cmake git \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /bin/

ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN python3.12 -m venv /opt/venv

# Same sources as custom/scripts/install.sh: the lock is a freeze of the host venv, so install it as-is.
# Local wheels are listed with host paths in the lock and installed from the build context instead.
RUN --mount=type=cache,target=/root/.cache/uv --mount=type=bind,target=/src \
    grep -v ' @ file://' /src/custom/requirements-lock.txt > /tmp/lock-pypi.txt \
    && uv pip install --python /opt/venv/bin/python --no-deps --index-strategy unsafe-best-match \
        --index-url https://download.pytorch.org/whl/cu130 --extra-index-url https://pypi.org/simple \
        -r /tmp/lock-pypi.txt

RUN --mount=type=cache,target=/root/.cache/uv --mount=type=bind,target=/src \
    wheels="$(sed -n 's|.* @ file://.*/||p' /src/custom/requirements-lock.txt | xargs -I{} find /src -name {})" \
    && uv pip install --python /opt/venv/bin/python --no-deps $wheels

# The PyPI wheel is CPU-only; build with CUDA for the RTX 3090 (sm_86).
RUN --mount=type=cache,target=/root/.cache/uv \
    CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=86" FORCE_CMAKE=1 \
    uv pip install --python /opt/venv/bin/python --no-deps --no-binary llama-cpp-python llama-cpp-python==0.3.35

FROM nvidia/cuda:${CUDA_VERSION}-runtime-ubuntu24.04

# gcc and the Python headers are used by torch.compile/triton at runtime; libgl1 and libglib2.0-0 by opencv.
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 python3.12-dev build-essential git libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Owned by the runtime user like the host venv: some packages write into site-packages at import (kgen/models).
COPY --from=build --chown=1000:1000 /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# ComfyUI creates temp/ (and other folders without a volume) under /app at startup.
RUN install -d -o 1000 -g 1000 /app
WORKDIR /app
COPY --chown=1000:1000 --exclude=custom --exclude=custom_nodes . /app

USER 1000:1000
EXPOSE 8188
# The base image's entrypoint only prints a CUDA banner to stdout.
ENTRYPOINT []
CMD ["python", "main.py", "--listen", "0.0.0.0", "--port", "8188", "--fast", "--disable-pinned-memory", "--gpu-only", "--enable-cors-header"]
