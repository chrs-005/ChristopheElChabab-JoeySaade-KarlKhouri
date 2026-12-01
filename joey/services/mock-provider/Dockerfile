# Joey Saade | Mock third-party notification provider | Dockerfile (Sprint II enhancement)
# A stand-in for an external e-mail/SMS API, run as its own container so Notifications reaches it over the network.
# Build from the repository root (the Compose file does this):
#   docker build -f joey/services/mock-provider/Dockerfile -t joey-saade/mock-provider:2.0.0 .
# The API key (MOCK_PROVIDER_API_KEY) is injected at run time; none is stored in the image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY joey/services/notifications/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY joey/__init__.py joey/mock_provider.py ./joey/

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER app

EXPOSE 8010
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health', timeout=2)"]

CMD ["python", "-m", "uvicorn", "joey.mock_provider:app", "--host", "0.0.0.0", "--port", "8010"]
