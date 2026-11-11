"""Shared Jinja templates (macros and partials) for every club app.

``core/web/templates/`` holds reusable building blocks only, never full
pages: each app keeps its own page templates and imports these, e.g.
``{% from "club/_header.j2" import club_header %}``.
"""

# Standard library imports
from pathlib import Path

# Third-party imports
from flask import Flask
from jinja2 import ChoiceLoader, FileSystemLoader

SHARED_TEMPLATES_DIR = Path(__file__).parent / "templates"


def register_shared_templates(app: Flask) -> None:
    """Make the shared templates loadable by the app, after its own templates.

    The app's own template folder keeps priority, so an app can still
    override a shared template by providing the same path.

    Args:
        app: Flask application to configure.
    """
    app.jinja_loader = ChoiceLoader(
        [app.jinja_loader, FileSystemLoader(str(SHARED_TEMPLATES_DIR))]
    )
