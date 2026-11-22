#!/bin/sh
set -e
export FLASK_APP=wsgi_qm:create_app
flask db upgrade
flask seed-trophies
# GUNICORN_MAX_REQUESTS: requests before a worker is recycled (0 = never; the
# E2E stack sets 0, a recycle mid-suite stalls requests past the test timeouts).
exec gunicorn --workers=2 --threads=4 --max-requests="${GUNICORN_MAX_REQUESTS:-1000}" --max-requests-jitter=100 --bind 0.0.0.0:8000 wsgi_qm:app
