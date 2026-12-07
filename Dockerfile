# syntax=docker/dockerfile:1
FROM python:3.11-slim

LABEL org.opencontainers.image.title="astra-bot" \
      org.opencontainers.image.description="Astra Community — Founder-Gated Discord Provisioning & 24/7 Serve Bot" \
      org.opencontainers.image.url="https://astra.zorven.app/bot.html" \
      org.opencontainers.image.source="https://github.com/tkodcumpeg4/astra"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ASTRA_DB_PATH=/data/astra_bot.db

WORKDIR /app

# Create non-root runtime user and persistent SQLite volume directory
RUN groupadd --gid 10001 astra \
    && useradd --uid 10001 --gid astra --create-home --shell /usr/sbin/nologin astra \
    && mkdir -p /data /app/bot/data

# Install Python dependencies first for layer caching
COPY bot/requirements.txt ./bot/requirements.txt
RUN pip install --no-cache-dir -r bot/requirements.txt

# Copy bot package and Monolith Ink branding PNGs (icons & 16:9 banners across all 5 themes)
COPY bot/ ./bot/
COPY assets/png/ ./assets/png/

RUN chown -R astra:astra /app /data

USER astra

# Build-time self-check: verifies discord.py, SQLite schema, cogs, persistent views, and theme assets
RUN python -m bot.main --check

VOLUME ["/data"]

CMD ["python", "-m", "bot.main"]
