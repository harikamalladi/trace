# Phase 8: the backend as one container, for Render.
# The demo repos and their embeddings are baked in at build time, so the
# server starts ready and makes no embedding calls for them.

FROM python:3.12-slim

# git: cloning repos people add, and listing their files
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Where the stored embeddings are published (the GitHub release "demo-data"),
# and the fingerprint they must match.
ARG DEMO_DATA_URL=https://github.com/harikamalladi/trace/releases/download/demo-data/demo-data.tar.gz
ARG DEMO_DATA_SHA256=055018a085da0207a068cdceda70f6d0348718485024a292b6cf10bda74d19ee

COPY eval/repos.json eval/repos.json
COPY deploy/fetch_demo_data.py deploy/fetch_demo_data.py
RUN DEMO_DATA_URL=$DEMO_DATA_URL DEMO_DATA_SHA256=$DEMO_DATA_SHA256 python deploy/fetch_demo_data.py

COPY script/ script/
COPY backend/ backend/

# Run as an ordinary user, not root: cloned code is never trusted.
RUN useradd --create-home trace && chown -R trace /app
USER trace

# Render tells the app which port to use through $PORT.
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
