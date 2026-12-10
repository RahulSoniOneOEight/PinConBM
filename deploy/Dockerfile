# Private PinakaContent queue worker. No public port; Baserow stays on Baserow Cloud.
FROM node:22-bookworm-slim

ARG OPENCODE_VERSION=2.5.0
ARG PLAYWRIGHT_MCP_VERSION=0.0.86
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/pincon \
    XDG_CONFIG_HOME=/home/pincon/.config

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates chromium curl ffmpeg fonts-dejavu-core git libgomp1 \
        python3 python3-pip python3-venv ripgrep tini \
    && rm -rf /var/lib/apt/lists/*

RUN npm install --global "@opencode/cli@${OPENCODE_VERSION}" \
        "@playwright/mcp@${PLAYWRIGHT_MCP_VERSION}" \
    && opencode --version

RUN useradd --create-home --uid 10001 --shell /bin/bash pincon \
    && mkdir -p /app /app/runs /app/.worker-state /app/reports \
        /opt/pincon /home/pincon/.config/opencode \
        /home/pincon/.local/share/opencode /home/pincon/.local/state \
    && chown -R pincon:pincon /app /opt/pincon /home/pincon

WORKDIR /app
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && chown -R pincon:pincon /opt/venv

COPY --chown=pincon:pincon . /app
COPY deploy/opencode.vps.jsonc /opt/pincon/opencode.vps.jsonc
COPY deploy/entrypoint.sh /usr/local/bin/pincon-entrypoint
RUN chmod 0755 /usr/local/bin/pincon-entrypoint \
    && chown -R pincon:pincon /app

USER pincon
HEALTHCHECK --interval=60s --timeout=10s --start-period=90s --retries=3 \
    CMD ["python3", "tools/worker_health.py", "--state-dir", "/app/.worker-state", "--max-age", "300"]
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/pincon-entrypoint"]
CMD []
