FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AEGIS_MODE=live AEGIS_HOST=0.0.0.0 AEGIS_PORT=8765 AEGIS_DB=/data/aegis.sqlite3
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY requirements-vision.txt ./requirements-vision.txt
RUN python -m pip install --no-cache-dir -r requirements-vision.txt
RUN useradd --system --uid 10001 --create-home aegis && mkdir -p /data && chown aegis:aegis /data
COPY app ./app
COPY web ./web
USER aegis
EXPOSE 8765
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=3s --start-period=30s --retries=3 CMD python -c "import ssl,urllib.request; urllib.request.urlopen('https://127.0.0.1:8765/healthz', context=ssl._create_unverified_context(), timeout=2)" || exit 1
CMD ["python", "-m", "app.server"]
