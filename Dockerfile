FROM node:26-alpine AS frontend-builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY assets/ ./assets/
COPY vite.config.js vite.front.config.js ./
# Vue fronts (front/: QuestMaster and the public site): their TypeScript types
# are checked against the API spec.
COPY front/ ./front/
COPY docs/api/openapi.yml ./docs/api/openapi.yml
# Templates Tailwind scans for classes: QuestMaster + the shared club macros.
COPY qm/templates/ ./qm/templates/
COPY core/web/templates/ ./core/web/templates/
RUN npm run build


FROM python:3.14-alpine3.23 AS builder
COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /bin/uv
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
FROM python:3.14-alpine3.23 AS common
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

# QuestMaster (questmaster.club-jdr.fr): owns migrations, scheduler and bot.
FROM common AS base
COPY --chmod=555 migrations/ ./migrations
COPY --chmod=555 qm/ ./qm
COPY --chmod=555 wsgi_qm.py ./
COPY --chmod=555 scheduler_entrypoint.py ./
COPY --from=frontend-builder --chmod=555 /app/qm/static/dist/ ./qm/static/dist/
COPY --from=frontend-builder --chmod=555 /app/qm/static/front/ ./qm/static/front/

FROM base AS app-test
COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /bin/uv
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-emit-project --extra test --extra lint -o /tmp/requirements-test.txt \
  && pip install --require-hashes --only-binary :all: --no-cache-dir -r /tmp/requirements-test.txt
COPY --chmod=555 tests/ ./tests

FROM base AS app
COPY --chmod=555 entrypoint.sh /entrypoint.sh
USER questmaster
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/ || exit 1
ENTRYPOINT ["/entrypoint.sh"]

# Public site (club-jdr.fr) on Nuxt (front/vitrine/), server-rendered. Image:
# ghcr.io/club-jdr/club-jdr-site. Reads QuestMaster's anonymous /api/v1/public/
# (NUXT_API_BASE, the `app` container); no database or Redis access. /media/ is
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
