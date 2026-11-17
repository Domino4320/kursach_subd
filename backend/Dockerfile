FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    xvfb \
    xauth \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements.txt && \
    pip install --no-cache-dir "kombu==5.4.2" && \
    playwright install --with-deps chromium

COPY backend/ /app/
COPY database/ /app/database/

EXPOSE 8000

CMD ["sh", "-c", "xvfb-run -a uvicorn app.main:app --host 0.0.0.0 --port 8000"]
