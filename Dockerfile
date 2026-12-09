FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
	PYTHONUNBUFFERED=1 \
	PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
	&& apt-get install -y --no-install-recommends build-essential \
	&& rm -rf /var/lib/apt/lists/*

# CPU-only torch by default; build with --build-arg TORCH_INDEX=https://download.pytorch.org/whl/cu130 for CUDA.
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements.txt ./
RUN pip install --upgrade pip \
	&& pip install --index-url "$TORCH_INDEX" "$(grep '^torch==' requirements.txt)" \
	&& pip install -r requirements.txt

COPY py/ /app/py/

ENV PYTHONPATH=/app/py
