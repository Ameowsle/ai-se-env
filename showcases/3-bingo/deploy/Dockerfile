# Implements: REQ-19, REQ-20, REQ-21, REQ-25, REQ-26
# Single-container deployment of the one deployable component from the component diagram:
# the Python standard-library game service, which starts the word-list service in-process
# (internal port 8001) and serves the static web front end (player view + host view).
#
# TICKET-1: no API/config change was needed for the idempotent-mark fix, but the fix lives in
# the front-end assets (src/app/static/player.html, player.js) as well as in the service, so the
# whole src/ tree - service, word lists and static assets - is baked into the image and shipped
# together. Rebuilding/redeploying therefore delivers the fixed mark handler to all clients.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    BIND_HOST=0.0.0.0 \
    CLIENT_HOST=127.0.0.1 \
    GAME_PORT=8000 \
    WORD_LIST_PORT=8001

WORKDIR /app

# Run as an unprivileged user; all state is in memory (REQ-24), nothing needs to be writable.
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

# Build context is the project root (see docker-compose.yml), so sources are copied from src/.
# src/app/static/ holds the HTML/JS front end and src/app/word_lists/ the local JSON word lists
# (REQ-6); both are copied here together with the code. The package uses only the Python
# standard library (REQ-25), so there is no requirements.txt to install.
COPY --chown=app:app src/ /app/src/

USER app

# 8000 = game service + web front end, 8001 = word-list service (internal only)
EXPOSE 8000 8001

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('GAME_PORT', '8000') + '/topics', timeout=2)"

# Same run command as the CoderAgent: python -m src.app.main
CMD ["python", "-m", "src.app.main"]
