FROM node:24-alpine AS frontend-builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY assets/ ./assets/
COPY vite.config.js vite.vitrine.config.js vite.front.config.js ./
# Vue front (front/): its TypeScript types are checked against the API spec.
COPY front/ ./front/
COPY docs/api/openapi.yml ./docs/api/openapi.yml
# Templates Tailwind scans for classes: both apps + the shared club macros.
COPY qm/templates/ ./qm/templates/
COPY vitrine/templates/ ./vitrine/templates/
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
  && adduser -D -g '' questmaster \n  && install -d -o questmaster -g questmaster /srv/media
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
COPY --chmod=555 vitrine/ ./vitrine
COPY --chmod=555 wsgi_vitrine.py ./
COPY --from=frontend-builder --chmod=555 /app/vitrine/static/dist/ ./vitrine/static/dist/
COPY --chmod=555 tests/ ./tests

FROM base AS app
COPY --chmod=555 entrypoint.sh /entrypoint.sh
USER questmaster
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/ || exit 1
ENTRYPOINT ["/entrypoint.sh"]

# Public site (club-jdr.fr): read-only on QuestMaster data, no migrations,
# no scheduler, no Discord bot. Image: ghcr.io/club-jdr/club-jdr-site.
FROM common AS vitrine
COPY --chmod=555 vitrine/ ./vitrine
COPY --chmod=555 wsgi_vitrine.py ./
COPY --from=frontend-builder --chmod=555 /app/vitrine/static/dist/ ./vitrine/static/dist/
USER questmaster
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD curl -f http://localhost:8000/healthz || exit 1
# Same settings as QuestMaster's entrypoint.sh (wide jitter so workers restart
# apart, access log with durations, no --preload: create_app() starts the
# logging queue listener thread), with one worker fewer for the read-only site.
ENTRYPOINT ["gunicorn", "--workers=2", "--threads=4", \
  "--max-requests=2000", "--max-requests-jitter=1000", \
  "--access-logfile", "-", "--access-logformat", "%(h)s \"%(r)s\" %(s)s %(b)s %(D)sus", \
  "--bind", "0.0.0.0:8000", "wsgi_vitrine:app"]
