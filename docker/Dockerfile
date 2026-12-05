# MirthCraft MCP server image (stdio or streamable-http).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MIRTHCRAFT_TARGET=dev \
    MIRTHCRAFT_CONFIG=/app/config/environments.yaml \
    MIRTHCRAFT_WORKSPACE=/data/workspace \
    MIRTHCRAFT_AUDIT_DIR=/data/audit

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libxml2 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY config ./config

RUN pip install --upgrade pip \
    && pip install ".[http]"

RUN useradd --create-home --uid 10001 mirthcraft \
    && mkdir -p /data/workspace /data/audit \
    && chown -R mirthcraft:mirthcraft /data /app

USER mirthcraft
VOLUME ["/data/workspace", "/data/audit"]
EXPOSE 8080

ENTRYPOINT ["mirthcraft"]
CMD ["serve", "--transport", "stdio"]
