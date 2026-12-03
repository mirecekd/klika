# syntax=docker/dockerfile:1

# ---- stage 1: build the panel ----
FROM node:22-alpine AS panel
WORKDIR /build
COPY panel/package.json panel/package-lock.json ./
RUN npm ci
COPY panel/ ./
RUN npm run build

# ---- stage 2: server runtime ----
FROM python:3.12-slim
ARG KLIKA_VERSION=dev

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY server/pyproject.toml /src/server/pyproject.toml
COPY server/klika /src/server/klika
RUN pip install /src/server && rm -rf /src
COPY --from=panel /build/dist /app/panel/dist

RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin klika \
    && mkdir /data && chown klika:klika /data

# Tokens are NOT part of the image: pass TOKEN_<DEVICE> / TOKEN_<DEVICE>_SCOPE via the
# environment, or mount an env file and point KLIKA_ENV_FILE at it. The server refuses to
# start without valid tokens.
ENV KLIKA_HOST=0.0.0.0 \
    KLIKA_PORT=8690 \
    KLIKA_DATA_DIR=/data \
    KLIKA_PANEL_DIST=/app/panel/dist \
    KLIKA_VERSION=${KLIKA_VERSION} \
    KLIKA_FORWARDED_ALLOW_IPS=127.0.0.1

USER 10001:10001
VOLUME /data
EXPOSE 8690

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/healthz' % os.environ['KLIKA_PORT'], timeout=4)"]

# KLIKA_FORWARDED_ALLOW_IPS: addresses whose X-Forwarded-* headers are trusted. Behind a
# reverse proxy on another host or Docker bridge network, set it to the proxy address.
CMD ["sh", "-c", "exec uvicorn klika.main:app --host \"$KLIKA_HOST\" --port \"$KLIKA_PORT\" --no-server-header --proxy-headers --forwarded-allow-ips=\"$KLIKA_FORWARDED_ALLOW_IPS\""]
