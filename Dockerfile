# SpeakCircle image, used by Render (and any other Docker host).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first, so code changes don't reinstall them on every build
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Run as a normal user, not root
RUN useradd -m -u 1000 app && mkdir -p data && chown -R app:app /app
USER app

# Render tells the app which port to use in $PORT; 8000 when running the image yourself.
# --proxy-headers: Render sits in front of the app and handles HTTPS.
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
