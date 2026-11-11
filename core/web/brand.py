"""Read the Club JDR design tokens published by the frontend build.

``assets/brand/build-tokens.mjs`` resolves ``assets/brand/tokens.json`` (the
design system's single source of truth) into ``assets/public/brand/tokens.json``,
which Vite copies to ``static/dist/brand/tokens.json`` in every app's build.
"""

# Standard library imports
import json
import logging
from pathlib import Path

# Third-party imports
from flask import current_app

logger = logging.getLogger(__name__)

TOKENS_PATH = Path("dist") / "brand" / "tokens.json"


def load_design_tokens() -> dict | None:
    """Load the resolved design tokens of the current app's build.

    Returns:
        The resolved tokens (brand, semantic, font, themes, contrast), or None
        when the assets have not been built yet or the file is unreadable.
    """
    path = Path(current_app.static_folder) / TOKENS_PATH
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.warning("Design tokens not found at %s: run 'npm run build'", path)
    except OSError, json.JSONDecodeError:
        logger.exception("Could not read design tokens at %s", path)
    return None
