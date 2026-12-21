#!/bin/sh
set -e
export FLASK_APP=wsgi_qm:create_app
flask db upgrade
flask seed-trophies
flask sync-help-guide
# GUNICORN_MAX_REQUESTS: requests before a worker is recycled (0 = never; the
# E2E stack sets 0, a recycle mid-suite stalls requests past the test timeouts).
# The wide jitter spreads the workers' restarts apart. No --preload: create_app()
# starts the logging queue listener thread, which a forked worker would not have.
exec gunicorn --workers=3 --threads=4 \
  --max-requests="${GUNICORN_MAX_REQUESTS:-2000}" --max-requests-jitter=1000 \
  --access-logfile - --access-logformat '%(h)s "%(r)s" %(s)s %(b)s %(D)sus' \
  --bind 0.0.0.0:8000 wsgi_qm:app
