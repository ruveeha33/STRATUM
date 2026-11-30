FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system stratum \
    && useradd --system --gid stratum stratum \
    && mkdir -p /data/repositories /data/artifacts /data/logs \
    && chown -R stratum:stratum /data /app

COPY --chown=stratum:stratum backend/ /app/
COPY --chown=stratum:stratum tests/ /app/tests/

USER stratum

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
