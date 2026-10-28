# Rice Mill API as a container image.
# Settings (DATABASE_URL, SECRET_KEY, CORS_ORIGINS, ...) come from environment variables at run time.

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Runs as an unprivileged user that can write only to uploads/.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home app \
    && mkdir -p uploads && chown app:app uploads
USER app

# Database migrations are a separate step: `alembic upgrade head` with the same image.
# Behind the hosting proxy, X-Forwarded-Proto is trusted so redirects keep https.
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --forwarded-allow-ips='*'"]
