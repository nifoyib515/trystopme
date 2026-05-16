FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY ["2026-05-13 19.53.26.jpg", "./2026-05-13 19.53.26.jpg"]
COPY ["2026-05-13 20.00.51.jpg", "./2026-05-13 20.00.51.jpg"]

ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "app.main"]
