"""Import-boundary test: ``core/`` never imports the app package (``qm``)."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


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


def test_core_never_imports_the_app():
    found = [
        f"{path.relative_to(ROOT)}: {module}"
        for path in sorted((ROOT / "core").rglob("*.py"))
        for module in sorted(_imported_modules(path))
        if module == "qm" or module.startswith("qm.")
    ]
    assert found == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from ..cli import errors", "qm.cli.errors"),
        ("from ..scheduler.jobs import run", "qm.scheduler.jobs"),
        ("from . import auth", "qm.api.auth"),
        ("import qm.api.errors", "qm.api.errors"),
    ],
)
def test_relative_imports_are_resolved(source, expected):
    """Relative imports are resolved, so a relative import is caught too."""
    assert expected in _imports_in(source, "qm.api")
