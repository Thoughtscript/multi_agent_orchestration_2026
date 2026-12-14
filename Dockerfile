FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agents/ agents/
COPY api/ api/
COPY supervisor/ supervisor/

ENV PYTHONUNBUFFERED=1
