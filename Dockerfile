# SentinelDesk API + demo page.
# Build:  docker build -t sentineldesk:local .
# Run:    docker run --rm -p 8000:8000 --env-file .env sentineldesk:local

# Small official Linux image with the same Python minor version as the dev venv (3.13).
FROM python:3.13-slim

# No .pyc files in the image; print logs immediately so they reach the container's log stream.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: Docker caches this layer and only reinstalls when requirements.txt changes,
# so editing code doesn't mean reinstalling every package.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only what the app reads at runtime. No .env: settings come from environment variables.
COPY sentineldesk/ sentineldesk/
COPY data/ data/

# Don't run as root: if the app were ever compromised, the attacker gets a normal user.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# 0.0.0.0 = listen on every network interface; 127.0.0.1 would only accept calls from inside the container.
CMD ["uvicorn", "sentineldesk.api:app", "--host", "0.0.0.0", "--port", "8000"]
