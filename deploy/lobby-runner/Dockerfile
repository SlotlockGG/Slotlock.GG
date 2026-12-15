FROM ubuntu:25.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 libcairo2 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SKIP_REQUIREMENTS_UPDATE=true
WORKDIR /work
