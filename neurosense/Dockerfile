# API server image. Build context is this folder; see .dockerignore for everything kept out of it.
#   docker build -t neurosense-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp: OpenMP runtime used by scikit-learn and torch
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only torch first, so pip does not pull the multi-gigabyte CUDA build for the other requirements
RUN pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements-server.txt .
RUN pip install -r requirements-server.txt

COPY ml/ ml/
# RAG assistant: the licence-checked documents, the embedding model and a prebuilt search index live in the image,
# so start-up needs no download and no 30-second index build; HF_HUB_OFFLINE then forbids runtime downloads.
# Placed before the app code, so editing server.py does not re-download the model.
COPY knowledge/ knowledge/
ENV HF_HOME=/app/.hf RAG_CACHE_DIR=/app/rag-cache RAG_EMBED_MODEL=intfloat/multilingual-e5-small
RUN python -c "import os; from pathlib import Path; from ml.rag.index import RagIndex, SentenceEmbedder; idx = RagIndex.load_or_build(Path('knowledge'), Path(os.environ['RAG_CACHE_DIR']), SentenceEmbedder(os.environ['RAG_EMBED_MODEL'])); print('[build] knowledge index:', idx.stats())"
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

# Only what the server imports. Data, datasets, secrets and large models are never copied in.
COPY settings.py storage.py auth.py clinic.py assistant.py consent.py observability.py server.py gesture_constants.py report_pdf.py rehab_recommender.py \
     brain_scan_analyzer.py voice_feedback.py ./
COPY db/ db/
# so the first admin can be created, and backups made, inside the container:
#   docker compose exec api python scripts/create_admin.py ...   /   docker compose exec api python scripts/backup.py
COPY scripts/create_admin.py scripts/backup.py scripts/
COPY models/rehab_plan_classifier.joblib models/rehab_difficulty_classifier.joblib \
     models/rehab_model_meta.json models/brain_scan_classifier_meta.json models/

# The scan model (.pt) is not in git. Mount it and point SCAN_MODEL_DIR at it (see docker-compose.yml).
RUN useradd --system --uid 10001 --create-home app \
    && mkdir -p data/scans data/voice_cache \
    && chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=15s --start-period=90s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=12)"

# One worker: the scan model lives in memory. --proxy-headers because nginx sits in front.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
