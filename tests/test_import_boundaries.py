"""Import-boundary tests between the app packages.

The REST API (``qm/api``) and the server-rendered views (``qm/views``) stay
independent so the Jinja UI can be retired by deleting ``qm/views`` without
touching the API: neither imports the other. The single exception is the
registration of the API blueprint in ``qm/views/__init__.py``. ``core/`` never
imports an app package (``qm``, ``vitrine``).
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REGISTRATION_EXCEPTION = ROOT / "qm" / "views" / "__init__.py"


def _module_name(path: Path) -> str:
    """Dotted module name of a source file under the repository root."""
    parts = path.relative_to(ROOT).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _package_of(path: Path) -> str:
    """Dotted package a source file's relative imports are resolved against."""
    module = _module_name(path)
    return module if path.name == "__init__.py" else module.rpartition(".")[0]


def _imports_in(source: str, package: str) -> set[str]:
    """Absolute names of every module a source imports (relative imports resolved).

    ``from a import b`` yields both ``a`` and ``a.b`` (``b`` may be a submodule).
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                base = base[: len(base) - (node.level - 1)]
                module = ".".join([*base, node.module] if node.module else base)
            else:
                module = node.module or ""
            names.add(module)
            names.update(f"{module}.{alias.name}" for alias in node.names)
    return names


def _imported_modules(path: Path) -> set[str]:
    """Absolute names of every module a source file imports."""
    return _imports_in(path.read_text(encoding="utf-8"), _package_of(path))


def _violations(package: str, forbidden: tuple[str, ...], allowed: set[Path] = frozenset()):
    """List ``file: module`` pairs where a package imports a forbidden one."""
    found = []
    for path in sorted((ROOT / package).rglob("*.py")):
        if path in allowed:
            continue
        for module in sorted(_imported_modules(path)):
            if any(module == f or module.startswith(f"{f}.") for f in forbidden):
                found.append(f"{path.relative_to(ROOT)}: {module}")
    return found


@pytest.mark.parametrize(
    ("package", "forbidden", "allowed"),
    [
        ("qm/api", ("qm.views",), set()),
        ("qm/views", ("qm.api",), {REGISTRATION_EXCEPTION}),
        ("core", ("qm", "vitrine"), set()),
        ("vitrine", ("qm",), set()),
    ],
    ids=["api-never-imports-views", "views-never-import-api", "core-is-app-free", "vitrine"],
)
def test_package_import_boundary(package, forbidden, allowed):
    """A package never imports a forbidden sibling (see the module docstring)."""
    assert _violations(package, forbidden, allowed) == []


def test_views_package_registers_the_api():
    """``qm/views/__init__.py`` does import the API (to register its blueprint)."""
    assert "qm.api" in _imported_modules(REGISTRATION_EXCEPTION)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from ..views import errors", "qm.views.errors"),
        ("from ..views.games import game_bp", "qm.views.games"),
        ("from . import auth", "qm.api.auth"),
        ("import qm.views.errors", "qm.views.errors"),
    ],
)
def test_relative_imports_are_resolved(source, expected):
    """Relative imports are resolved, so ``from ..views`` in ``qm/api`` is caught."""
    assert expected in _imports_in(source, "qm.api")
