# syntax=docker/dockerfile:1
# Build from the repo root: docker build -f docker/Dockerfile -t comfyui .
# Folders git ignores (models, custom_nodes, user, ...) are not in the image; mount them under /app.

# Layers go from rarely to often changed, so a rebuild makes, and other machines pull, only the last ones:
# base packages (8 GB), comfy-* packages (300 MB, bumped by most upstream merges), code (60 MB).

# Split so that bumping a comfy-* package leaves base.txt, and the layer installed from it, unchanged.
FROM ubuntu:24.04 AS requirements
COPY docker/requirements.txt /
RUN grep '^comfy-' /requirements.txt > /comfy.txt && grep -v '^comfy-' /requirements.txt > /base.txt

# CUDA 13.1 matches the cu130 torch index and wheels below; change them together.
FROM nvidia/cuda:13.1.0-devel-ubuntu24.04 AS build

RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 python3.12-venv python3.12-dev build-essential cmake git \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /bin/

ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN python3.12 -m venv /opt/venv

# docker/requirements.txt is compiled from docker/requirements.in and pins every package, so install it as-is.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,from=requirements,source=/base.txt,target=/tmp/base.txt \
    uv pip install --python /opt/venv/bin/python --no-deps --index-strategy unsafe-best-match \
        --index-url https://download.pytorch.org/whl/cu130 --extra-index-url https://pypi.org/simple \
        -r /tmp/base.txt

# spark-h3-kitchen is not on PyPI: take it from the ComfyUI-Spark-H3 pack release.
# Must match the pack version in custom_nodes/ComfyUI-Spark-H3 (0.2.0); update the tag, checksum and wheel together.
ADD --checksum=sha256:ac1f20ad20fd8c0170149722c5c24abee170f20bd82c0ab87e93b9c469579f59 \
    https://github.com/zechengtang/Spark-H3/releases/download/comfyui-v0.2.0/ComfyUI-Spark-H3-0.2.0-linux-x86_64-sm86-cu130.zip /tmp/spark-h3.zip
RUN --mount=type=cache,target=/root/.cache/uv \
    python3.12 -I -c "import zipfile; zipfile.ZipFile('/tmp/spark-h3.zip').extractall('/tmp')" \
    && uv pip install --python /opt/venv/bin/python --no-deps \
        /tmp/ComfyUI-Spark-H3/wheelhouse/spark_h3_kitchen-0.2.37+spark.h3.sm86.cu130.1-cp312-abi3-linux_x86_64.whl

# The PyPI wheel is CPU-only; build with CUDA for the RTX 3090 (sm_86).
RUN --mount=type=cache,target=/root/.cache/uv \
    CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=86" FORCE_CMAKE=1 \
    uv pip install --python /opt/venv/bin/python --no-deps --no-binary llama-cpp-python llama-cpp-python==0.3.35

FROM nvidia/cuda:13.1.0-runtime-ubuntu24.04

# gcc and the Python headers are used by torch.compile/triton at runtime; libgl1 and libglib2.0-0 by opencv.
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3.12 python3.12-dev build-essential git libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Owned by the runtime user like the host venv: some packages write into site-packages at import (kgen/models).
COPY --from=build --chown=1000:1000 /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
USER 1000:1000
RUN --mount=type=bind,from=ghcr.io/astral-sh/uv:0.12.10,source=/uv,target=/bin/uv \
    --mount=type=bind,from=requirements,source=/comfy.txt,target=/tmp/comfy.txt \
    uv pip install --python /opt/venv/bin/python --no-cache --no-deps -r /tmp/comfy.txt
USER root

# ComfyUI creates temp/ (and other folders without a volume) under /app at startup.
RUN install -d -o 1000 -g 1000 /app
WORKDIR /app
COPY --chown=1000:1000 --exclude=docker . /app
RUN --mount=type=bind,source=docker/check_requirements.py,target=/tmp/check_requirements.py \
    python /tmp/check_requirements.py

USER 1000:1000
# The base image's entrypoint only prints a CUDA banner to stdout.
ENTRYPOINT []
# Server options live in docker/compose.yaml (command).
CMD ["python", "main.py"]
