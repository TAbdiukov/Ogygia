FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends kannel=1.4.5-12 curl tcpdump \
    && rm -rf /var/lib/apt/lists/*
