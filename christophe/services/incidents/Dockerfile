FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY christophe/services/incidents/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt
COPY joey/__init__.py joey/common.py joey/schema.sql ./joey/
COPY christophe/__init__.py christophe/common.py christophe/delivery.py christophe/incidents.py christophe/schema.sql ./christophe/
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app && mkdir /data && chown app:app /data
USER app
ENV DATABASE_PATH=/data/sprint2.db
VOLUME ["/data"]
EXPOSE 8006
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8006/openapi.json', timeout=2)"]
CMD ["python", "-m", "uvicorn", "christophe.incidents:app", "--host", "0.0.0.0", "--port", "8006"]
