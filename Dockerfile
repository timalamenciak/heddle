FROM python:3.14.7-slim-bookworm@sha256:23c59390fc717bf09f9336908199a0ae75d9c4264bf296123f94ad772fea3b52

WORKDIR /app

# Create non-root user before installing anything
RUN groupadd --system heddle && useradd --system --gid heddle heddle

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY . .

# Collect static assets (placeholder creds; no DB touched during collectstatic)
RUN SECRET_KEY=collectstatic-placeholder-build-only-not-a-real-secret-xxxxxxxxxxx \
    DATABASE_URL=postgres://x:x@localhost/x \
    ALLOWED_HOSTS=localhost \
    DJANGO_SETTINGS_MODULE=config.settings.production \
    python manage.py collectstatic --noinput

# Runtime as non-root
USER heddle

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "2", \
     "--timeout", "60"]
