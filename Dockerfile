FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Зависимости берутся из pyproject: локальный requirements содержит Windows-пути.
COPY pyproject.toml ./
RUN python -c "import tomllib; from pathlib import Path; deps=tomllib.loads(Path('pyproject.toml').read_text())['project']['dependencies']; Path('/tmp/dependencies.txt').write_text('\n'.join(deps))" \
    && pip install -r /tmp/dependencies.txt

RUN useradd --create-home app \
    && mkdir -p /app/media /app/beat /app/static /app/staticfiles \
    && chown -R app:app /app

COPY --chown=app:app . .
USER app

CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--access-logfile=-", "--error-logfile=-"]
