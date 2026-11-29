FROM python:3.11-slim-bookworm AS builder

WORKDIR /tmp
COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

FROM python:3.11-slim-bookworm

# Install system dependencies for WeasyPrint and magic
RUN apt-get update --fix-missing && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    file \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /root/.local /home/appuser/.local
ENV PATH=/home/appuser/.local/bin:$PATH

# Copy application code (excluding .env, venv via .dockerignore)
COPY --chown=appuser:appuser alembic/ alembic/
COPY --chown=appuser:appuser alembic.ini .
COPY --chown=appuser:appuser app/ app/
COPY --chown=appuser:appuser gunicorn.conf.py requirements.txt ./

RUN mkdir -p /app/uploads && chown -R appuser:appuser /app/uploads

USER appuser

ENV ENVIRONMENT=production \
    LOG_FORMAT=json \
    PYTHONUNBUFFERED=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

# Migrations are a separate release step: `alembic upgrade head` with this image.
CMD ["gunicorn", "app.main:app", "-c", "gunicorn.conf.py"]
