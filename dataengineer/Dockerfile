FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1

WORKDIR /app

RUN pip install --no-cache-dir poetry==2.2.1

COPY pyproject.toml poetry.lock* ./
RUN poetry install --no-root --only main

COPY src ./src
COPY configs ./configs
COPY scripts ./scripts
COPY lade_inspector.py ./lade_inspector.py
COPY run_crawl.py ./run_crawl.py
RUN chmod +x ./scripts/sync_duckdb.sh

EXPOSE 8080

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8080"]
