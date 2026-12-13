# ---- dashboard build ----
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY web/ .
RUN npm run build

# ---- runtime: Playwright image already has Chromium + system deps ----
FROM mcr.microsoft.com/playwright/python:v1.49.0-noble
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend DATA_DIR=/data
COPY pyproject.toml ./
COPY backend/ backend/
RUN pip install --no-cache-dir . && playwright install chromium
COPY --from=web /backend/app/static backend/app/static
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
