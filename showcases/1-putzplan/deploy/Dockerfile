# Build context is the project root: docker build -f deploy/Dockerfile .
#
# The application is a single deployable component (the ChoreCli command line
# program) implemented with the Python standard library only, so there is no
# deploy/requirements.txt and nothing to pip install.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Only files that really exist in the project are copied.
COPY src/ /app/src/
COPY deploy/run.sh /app/deploy/run.sh

RUN chmod +x /app/deploy/run.sh

# The JSON state file defaults to chores.json in the working directory (/app),
# which is ephemeral inside the container.  Mount a host directory and pass
# --file to keep the history between container runs, e.g.
#   docker run --rm -v "$PWD/data:/data" chores --file /data/chores.json assignments
VOLUME ["/data"]

# run.sh without arguments prints the usage help and exits 0; every argument is
# forwarded to the CLI, e.g. `docker run --rm chores housemate add Alice`.
ENTRYPOINT ["/app/deploy/run.sh"]
