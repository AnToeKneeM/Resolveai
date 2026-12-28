# Stage 1: build the website. Node is not needed afterwards.
FROM node:24-slim AS website
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: the app, which also serves the built website.
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL=sqlite:////data/resolveai.db
WORKDIR /srv/resolveai/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=website /build/dist ../frontend/dist

# Run as an ordinary user that can write only to /data.
RUN useradd --system resolveai && mkdir /data && chown resolveai /data
USER resolveai
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD \
    ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["sh", "-c", "python -m app.db.seed --if-empty && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
