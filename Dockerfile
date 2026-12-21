FROM node:24-slim AS ui
WORKDIR /ui
COPY package*.json ./
RUN npm ci --no-audit
COPY *.tsx *.ts tsconfig.json *.css index.html ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /opt/copilot
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock ./
RUN --mount=type=cache,target=/root/.cache/pip pip install --retries 6 --timeout 80 -r requirements.lock
COPY *.py alembic.ini ./
COPY migrations migrations
COPY --from=ui /ui/dist dist
USER 10001
EXPOSE 8000
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000"]

