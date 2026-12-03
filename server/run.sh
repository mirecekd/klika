#!/usr/bin/env bash
# server/run.sh - run from a checkout with the venv in server/.venv
set -euo pipefail
cd "$(dirname "$0")"
ENV_FILE="${KLIKA_ENV_FILE:-../.env}"
if [ -z "${KLIKA_PORT:-}" ] && [ -f "$ENV_FILE" ]; then
  KLIKA_PORT="$(grep -E '^KLIKA_PORT=' "$ENV_FILE" | tail -n1 | cut -d= -f2- | tr -d '[:space:]"' || true)"
fi
exec .venv/bin/uvicorn klika.main:app --host "${KLIKA_HOST:-127.0.0.1}" --port "${KLIKA_PORT:-8690}" \
  --no-server-header --proxy-headers --forwarded-allow-ips="${KLIKA_FORWARDED_ALLOW_IPS:-127.0.0.1}"
