# Lecture Bingo - game service image.
#
# The build context is the project root (see deploy/docker-compose.yml: context: ..),
# so the whole project is available here: src/app (the standard-library HTTP JSON API plus
# the static mobile web app in src/app/static) and data/wordlists (the JSON word lists read
# by the word-list module). The app uses the Python standard library only, so there is no
# requirements.txt and no package installation step.

FROM python:3.12-slim

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    BINGO_HOST=0.0.0.0 \
    BINGO_PORT=8000

WORKDIR /app

# Everything the service needs at runtime lives in the project root:
#   src/app/main.py        entry point (API + static web app)
#   src/app/static/        index.html and app.js served to the phone
#   data/wordlists/*.json  topics and word lists (REQ-6)
COPY . /app

EXPOSE 8000

# Minimal container health check without extra packages (the slim image has no curl).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python3", "-c", "import os, sys, urllib.request; port = os.environ.get('BINGO_PORT', '8000'); sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/topics' % port, timeout=4).status == 200 else 1)"]

CMD ["sh", "-c", "exec python3 src/app/main.py --host \"${BINGO_HOST:-0.0.0.0}\" --port \"${BINGO_PORT:-8000}\""]
