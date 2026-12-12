FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home appuser
COPY app ./app
COPY asgi.py ./
COPY migrations ./migrations
COPY alembic.ini ./
COPY scripts/init_env.py ./scripts/init_env.py
COPY --from=frontend /build/app/static ./app/static
USER appuser
EXPOSE 8000
CMD ["python", "-m", "app.cli", "web"]
