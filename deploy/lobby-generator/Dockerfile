# Image that generates lobbies with custom APWorlds for the website, without network access.
# It holds only the operating system and Python. The website mounts, read-only, its own virtualenv at the same path
# (so it needs the same Python as the server: Ubuntu 25.04's python3) and a copy of the generator code without any
# website data or settings. Build it on the server:
#   docker build -t slotlock-lobby-generator deploy/lobby-generator
FROM ubuntu:25.04

# hadolint ignore=DL3008
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 libcairo2 ca-certificates && \
    rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SKIP_REQUIREMENTS_UPDATE=true
WORKDIR /work
