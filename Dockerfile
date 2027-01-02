# One image for the API and the background worker. Builds on x86 and ARM (Oracle Ampere).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app:/app/backend \
    RAQEEB_AGENT1_LOG_DIR=/data/agent1-logs

WORKDIR /app

# Test and demo tools are not needed on the server.
# extra_ca is optional: on a PC whose antivirus re-signs HTTPS, pass its root
# certificate (see deploy/README.md). It is used for this step only, not kept.
COPY requirements.txt .
RUN --mount=type=secret,id=extra_ca \
    grep -viE '^(pytest|streamlit)' requirements.txt > /tmp/requirements.txt \
    && if [ -f /run/secrets/extra_ca ]; then \
         cat /etc/ssl/certs/ca-certificates.crt /run/secrets/extra_ca > /tmp/ca.pem; \
         export PIP_CERT=/tmp/ca.pem; \
       fi \
    && pip install -r /tmp/requirements.txt \
    && rm -f /tmp/requirements.txt /tmp/ca.pem

COPY ai ./ai
COPY backend ./backend

# Run as a normal user; only these folders are writable.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/agent1-logs ai/SOP_Compliance_RAG_Agent/semantic_search/data/index \
    && chown -R app:app /data ai/SOP_Compliance_RAG_Agent/semantic_search/data/index
USER app

WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

# Only Caddy can reach this port, so its forwarded headers are trusted.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
