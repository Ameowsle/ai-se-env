FROM python:3.12-slim

# The app uses the Python standard library only: no requirements.txt, no pip install.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src \
    FLATSHARE_HOST=0.0.0.0 \
    FLATSHARE_PORT=8000 \
    FLATSHARE_DB=/data/data.db

WORKDIR /app

# Build context is the project root (deploy/../), so src/ lives next to deploy/.
COPY src/ ./src/

RUN mkdir -p /data

VOLUME ["/data"]

EXPOSE 8000

CMD ["python3", "src/app/main.py"]
