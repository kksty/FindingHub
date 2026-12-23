FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build
FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY migrations migrations
COPY alembic.ini .
COPY --from=web /web/dist frontend/dist
RUN mkdir data && chown 10001 data
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn backend.main:app --host 0.0.0.0 --no-access-log"]
