# Build context is the project root (see docker-compose.yml: context: ..).
# Pure Python 3 standard library: no pip install step, no requirements file.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000 \
    EXPENSE_DB=/app/data/expenses.db

WORKDIR /app

# Only the Python sources are needed: the static front end lives in src/app/static.
COPY src/ ./src/

# Directory that holds the SQLite file (mounted as a volume so data survives restarts).
RUN mkdir -p /app/data

# The server binds to 127.0.0.1 only (REQ-28), so the container must use host networking.
EXPOSE 8000

CMD ["python3", "src/app/main.py"]
