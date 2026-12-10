#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ "${1:-}" == "--healthcheck" ]]; then
    exec python3 /app/tools/worker_health.py \
        --state-dir "${PINCON_STATE_DIR:-/app/.worker-state}" \
        --max-age "${PINCON_HEALTH_MAX_AGE:-300}"
fi

# Allow a documented smoke-test or shell override (Coolify command field).
case "${1:-}" in
    /opt/venv/bin/python|opencode|bash|sh)
        exec "$@"
        ;;
esac

# The VPS browser wrapper is headless and uses the system Chromium. The host
# config in the repository is left unchanged for Windows/macOS development.
if [[ -f /opt/pincon/opencode.vps.jsonc ]]; then
    cp /opt/pincon/opencode.vps.jsonc /app/opencode.jsonc
fi

# Playwright storage state is a secret. Coolify mounts it read-only; it is
# never copied into the image and never printed.
if [[ -f /run/secrets/pincon/auth.json ]]; then
    ln -sfn /run/secrets/pincon/auth.json /app/auth.json
fi

exec /opt/venv/bin/python /app/tools/vps_worker.py "$@"
