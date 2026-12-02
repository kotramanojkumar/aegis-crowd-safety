FROM python:3.11-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY vision/requirements.txt /app/vision/requirements.txt
RUN pip install --no-cache-dir -r /app/vision/requirements.txt

COPY vision /app/vision
ENV PYTHONPATH=/app

CMD ["python", "-m", "vision.worker"]
