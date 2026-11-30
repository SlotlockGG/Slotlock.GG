# Image that tests submitted apworlds for the website's apworld submission page.
# Build from the repository root:
#   docker build -f deploy/apworld-tester/Dockerfile -t slotlock-apworld-tester .
# The website runs it once per submission, with no network:
#   docker run --rm -i --network none slotlock-apworld-tester < my.apworld > result.tar.gz
#
# Layout matches the Archipelago Index's checker image (/ap/archipelago, /ap/empty.apworld,
# /ap/supported_worlds), because some fuzzer hooks look for those paths.

FROM python:3.13 AS cython-builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "setuptools>=75,<81" cython
COPY _speedups.pyx intset.h ./
RUN cythonize -b -i _speedups.pyx

# Kingdom Hearts 1 from upstream Archipelago 0.6.8 (MIT): the gerpocalypse fuzz hook generates with it.
FROM python:3.13-slim AS kh1
ADD --checksum=sha256:2e957e6cd466d311a3db05f71d4a7525c71858ddfe0eebb7465380a1fa80c3ff \
    https://codeload.github.com/ArchipelagoMW/Archipelago/tar.gz/refs/tags/0.6.8 /tmp/archipelago.tar.gz
RUN mkdir /src && tar -xzf /tmp/archipelago.tar.gz -C /src --strip-components=1 Archipelago-0.6.8/worlds/kh1 && \
    rm -rf /src/worlds/kh1/test && cd /src/worlds && python -m zipfile -c /kh1.apworld kh1

# ionium-ap/Archipelago-fuzzer (MIT), at the commit the Archipelago Index pins.
FROM python:3.13-slim AS fuzzer
ARG FUZZER_COMMIT=de22ba1cfbca23e82823dd0d0023605ac775c918
ADD --checksum=sha256:877da67ac2a03f358b5eb72985133854fb579525e8dae07547380b65a1652a74 \
    https://codeload.github.com/ionium-ap/Archipelago-fuzzer/tar.gz/${FUZZER_COMMIT} /tmp/fuzzer.tar.gz
RUN mkdir /fuzzer && tar -xzf /tmp/fuzzer.tar.gz -C /fuzzer --strip-components=1

FROM python:3.13-slim
ARG FUZZER_COMMIT=de22ba1cfbca23e82823dd0d0023605ac775c918
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 FUZZER_COMMIT=${FUZZER_COMMIT}
WORKDIR /ap/archipelago

# Some requirements build from source; the compilers are removed again once everything is installed.
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ libc6-dev pkg-config libcairo2-dev libcairo2 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
COPY --from=cython-builder /build/*.so ./
# Only the worlds the core needs: a submission is tested on its own, as in the Index.
RUN find worlds -mindepth 1 -maxdepth 1 -type d \
        ! -name generic ! -name tracker ! -name tracker_addons ! -name _bizhawk ! -name _manual \
        -exec rm -rf {} + && \
    python ModuleUpdate.py -y && \
    apt-get purge -y gcc g++ libc6-dev pkg-config libcairo2-dev && apt-get autoremove -y

COPY --from=fuzzer /fuzzer/fuzz.py /fuzzer/fuzz.py
COPY --from=fuzzer /fuzzer/hooks /fuzzer/hooks
COPY --from=kh1 /kh1.apworld /tmp/kh1.apworld
# Eijebong/empty-apworld 0.0.1 (MIT): the no-restrictive-starts fuzz hook adds it to every generation.
ADD --checksum=sha256:c258668f5a2767e266460a4613094fa940f7dff0badeccf69bc9d5b6c03b1efa \
    https://github.com/Eijebong/empty-apworld/releases/download/0.0.1/empty.apworld /ap/empty.apworld
RUN mkdir -p /ap/supported_worlds Players custom_worlds && \
    mv /tmp/kh1.apworld "/ap/supported_worlds/kh1-$(python -c 'from Utils import __version__; print(__version__)').apworld" && \
    useradd --create-home tester && chown -R tester /ap

ENV SKIP_REQUIREMENTS_UPDATE=true
USER tester
ENTRYPOINT ["python", "/ap/archipelago/deploy/apworld-tester/run_tests.py", "--ap-root", "/ap/archipelago", "--fuzzer-dir", "/fuzzer"]
