# Karl Khouri | Security Playbook and Response Automation | Dockerfile (Sprint II)
# Build from the repository root so the image uses the existing karl/ and joey/ packages:
#   docker build -f karl/services/playbooks/Dockerfile -t karl-khouri/playbooks:2.0.0 .
# Dockerfile.dockerignore (next to this file) limits the build context to the files copied below.
# No secret is stored in the image: AUTH_SECRET, SERVICE_AUTH_SECRET and AUDIT_SERVICE_AUTH_SECRET are injected at run time.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY karl/services/playbooks/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

# Only the modules this service imports.
COPY joey/__init__.py joey/common.py joey/outbox.py joey/schema.sql ./joey/
COPY karl/__init__.py karl/common.py karl/playbooks.py karl/schema.sql ./karl/

# Run as an unprivileged user. /data holds the shared SQLite database and is mounted as a volume.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir /data && chown app:app /data
USER app
ENV DATABASE_PATH=/data/sprint2.db
VOLUME ["/data"]

EXPOSE 8008
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8008/openapi.json', timeout=2)"]

CMD ["python", "-m", "uvicorn", "karl.playbooks:app", "--host", "0.0.0.0", "--port", "8008"]
