FROM node:26-alpine AS frontend-builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY assets/ ./assets/
# Generated from the tokens too: `npm run build` checks it is up to date.
COPY deploy/nginx/maintenance/ ./deploy/nginx/maintenance/
COPY vite.config.js ./
# Vue fronts (front/: QuestMaster and the public site): their TypeScript types
# are checked against the API spec.
COPY front/ ./front/
COPY docs/api/openapi.yml ./docs/api/openapi.yml

FROM frontend-builder AS front-builder
RUN npm run build

# QuestMaster's Vue front (questmaster.club-jdr.fr), static. Image:
# ghcr.io/club-jdr/questmaster-front. Serves every page path, and passes /api/ and
# /discord/ to the `back` container (API_UPSTREAM), /api/v1/events/ to `events`
# (EVENTS_UPSTREAM).
FROM nginxinc/nginx-unprivileged:1.31-alpine AS front
ENV API_UPSTREAM=http://back:8000 \
  EVENTS_UPSTREAM=http://events:8000 \
  SITE_BASE_URL=https://club-jdr.fr \
  QM_VERSION=dev \
  PAGESPEED_API_KEY= \
  NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
  NGINX_ENVSUBST_FILTER="^(API_UPSTREAM|EVENTS_UPSTREAM|SITE_BASE_URL|QM_VERSION|PAGESPEED_API_KEY|NGINX_LOCAL_RESOLVERS)$"
COPY docker/front/default.conf.template /etc/nginx/templates/default.conf.template
COPY docker/front/security_headers.conf /etc/nginx/security_headers.conf
COPY --from=front-builder /app/front/qm/dist/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1


FROM python:3.14-alpine3.24 AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
WORKDIR /app
RUN apk add --no-cache \
  bash \
  build-base \
  jpeg-dev \
  libffi-dev \
  libxml2-dev \
  libxslt-dev \
  postgresql-dev \
  python3-dev \
  tzdata \
  zlib-dev
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-emit-project -o /tmp/requirements.txt \
  && pip install --require-hashes --only-binary :all: --no-cache-dir --prefix=/install -r /tmp/requirements.txt


# Shared runtime: Python deps + the domain package used by every app.
FROM python:3.14-alpine3.24 AS common
WORKDIR /questmaster
RUN apk add --no-cache \
  curl \
  jpeg \
  libffi \
  libpq \
  libxml2 \
  libxslt \
  musl-locales \
  musl-locales-lang \
  tzdata \
  zlib \
  && adduser -D -g '' questmaster \
  && install -d -o questmaster -g questmaster /srv/media
ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  TZ=Europe/Paris \
  MUSL_LOCPATH="/usr/share/i18n/locales/musl" \
  LANG=fr_FR.UTF-8 \
  LANGUAGE=fr_FR:fr \
  LC_ALL=fr_FR.UTF-8
COPY --from=builder --chmod=555 /install /usr/local
COPY --chmod=555 config ./config
COPY --chmod=555 core/ ./core

# QuestMaster's API: owns migrations, scheduler, CLI and bot. No page, no static file.
# The same image runs the live updates (asgi_events.py, the `events` container).
FROM common AS base
COPY --chmod=555 migrations/ ./migrations
COPY --chmod=555 qm/ ./qm
COPY --chmod=555 wsgi_qm.py asgi_events.py ./
COPY --chmod=555 scheduler_entrypoint.py ./

FROM base AS back-test
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-emit-project --extra test --extra lint -o /tmp/requirements-test.txt \
  && pip install --require-hashes --only-binary :all: --no-cache-dir -r /tmp/requirements-test.txt
COPY --chmod=555 tests/ ./tests

FROM base AS back
COPY --chmod=555 entrypoint.sh /entrypoint.sh
USER questmaster
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/api/v1/health/ || exit 1
ENTRYPOINT ["/entrypoint.sh"]

# Public site (club-jdr.fr) on Nuxt (front/vitrine/), server-rendered. Image:
# ghcr.io/club-jdr/club-jdr-site. Reads QuestMaster's anonymous /api/v1/public/
# (NUXT_API_BASE, the `back` container); no database or Redis access. /media/ is
# the reverse proxy's; without one (dev, CI), NUXT_MEDIA_ROOT serves the volume.
FROM frontend-builder AS site-builder
RUN NUXT_TELEMETRY_DISABLED=1 npm run build:site

FROM node:26-alpine AS site
WORKDIR /site
ENV NODE_ENV=production \
  NITRO_PORT=3000 \
  NUXT_TELEMETRY_DISABLED=1 \
  TZ=Europe/Paris
COPY --from=site-builder --chown=node:node /app/front/vitrine/.output ./.output
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:3000/healthz || exit 1
CMD ["node", ".output/server/index.mjs"]
