"""Entry point for the dedicated `scheduler` docker-compose service.

Creates the Flask app — which starts APScheduler when ``QM_RUN_SCHEDULER=1``
(see `qm/__init__.py`) — then blocks until the container is stopped, and lets the
running jobs finish. Job execution happens on APScheduler's own threads; no web
server is started here, the app object only provides the app context jobs need.
"""

import signal
import sys

from qm import create_app


def _stop(_signum, _frame) -> None:
    """Turn ``docker stop``'s SIGTERM (which PID 1 ignores by default) into an exit."""
    sys.exit(0)


def main() -> None:
    """Run the scheduler until SIGTERM, then wait for the jobs in progress.

    Killing a Discord task between its call and its commit would repeat the call.
    """
    signal.signal(signal.SIGTERM, _stop)
    app = create_app()
    try:
        signal.pause()
    finally:
        scheduler = app.extensions.get("scheduler")
        if scheduler is not None and scheduler.running:
            scheduler.shutdown(wait=True)


if __name__ == "__main__":
    main()
