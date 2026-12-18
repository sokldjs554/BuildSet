FROM node:22-bookworm-slim AS js
FROM python:3.12-slim
COPY --from=js /usr/local/bin/node /usr/local/bin/
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_THREAD_LIMIT=2
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; python -m pip install --no-cache-dir -r requirements.txt && node --version
COPY --chown=10001:10001 web web
COPY --chown=10001:10001 buildset buildset
COPY --chown=10001:10001 lab/__init__.py lab/identity.py lab/paths.py lab/limits.py lab/impact.py lab/retrieval.py lab/eval.py lab/review.py lab/table.py lab/units.py lab/reading.py lab/graph.py lab/
COPY --chown=10001:10001 scripts/solve.mjs scripts/trace.mjs scripts/
ARG BUILD_SHA=local
ENV BUILD_SHA=$BUILD_SHA
USER 10001
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/api/health')"
CMD ["python","-m","uvicorn","buildset.api:app","--host","0.0.0.0","--port","3000"]
