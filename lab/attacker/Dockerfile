FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

# Hanya alat standar untuk latihan di lab lokal.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        hydra \
        nmap \
        python3 \
        sqlmap \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /lab
CMD ["sleep", "infinity"]
