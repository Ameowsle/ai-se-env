# Dockerfile for the FlatShare CLI (single deployable component, see design/components.mmd).
# Build context is the project root:  docker build -f deploy/Dockerfile -t flatshare .
FROM python:3.12-slim

LABEL org.opencontainers.image.title="flatshare"
LABEL org.opencontainers.image.description="Local chore-rotation CLI (no GUI, no network access)"

# The CLI is a pure Python standard-library application: no pip install step is required.
WORKDIR /app

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Build context = project root, so the package lives at src/app/.
COPY src/ ./src/

# State (flatshare.json, REQ-7/REQ-28) is kept on a volume so it survives the container.
RUN mkdir -p /app/data
VOLUME ["/app/data"]

# Run command of the CoderAgent:  python -m app.main
ENTRYPOINT ["python", "-m", "app.main"]
# A CLI container started without arguments shows --help and exits 0 (REQ-1).
CMD ["--help"]
