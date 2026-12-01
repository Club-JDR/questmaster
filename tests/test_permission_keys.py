"""Permission keys are written once, in core/permissions.py (audit #21)."""

import pathlib
import re

from core.permissions import PERMISSION_KEYS

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG = ROOT / "core" / "permissions.py"
LITERAL = re.compile("|".join(rf"[\"']{re.escape(key)}[\"']" for key in PERMISSION_KEYS))


def test_no_permission_key_is_written_outside_the_catalog():
    """Elsewhere a key is a constant: a renamed one then fails at import."""
    found = [
        f"{path.relative_to(ROOT).as_posix()}:{number}"
        for folder in ("core", "qm", "config")
        for path in (ROOT / folder).rglob("*.py")
        if path != CATALOG
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if LITERAL.search(line)
    ]
    assert found == []
