"""Consistency tests between ``docs/api/openapi.yml`` and the API's routes.

Endpoints ship with their OpenAPI path in the same commit and
the frontend generates its types from the spec, so a route missing from the
spec, a documented path that no longer exists, or a dangling ``$ref`` fails CI.
"""

import re
from pathlib import Path

import pytest
import yaml
from openapi_spec_validator import OpenAPIV30SpecValidator, OpenAPIV31SpecValidator

SPEC_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.yml"
API_PREFIX = "/api/v1"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def spec():
    """The parsed OpenAPI document."""
    return yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))


def test_spec_is_structurally_valid(spec):
    """The document follows the OpenAPI specification it declares."""
    v31 = spec["openapi"].startswith("3.1")
    validator = OpenAPIV31SpecValidator if v31 else OpenAPIV30SpecValidator
    errors = [f"{list(e.absolute_path)}: {e.message}" for e in validator(spec).iter_errors()]
    assert errors == []


def _normalise(path: str) -> str:
    """Blank out path parameter names (``{slug}``, ``<int:id>`` → ``{}``)."""
    path = re.sub(r"<(?:[a-z]+:)?[A-Za-z_]+>", "{}", path)
    return re.sub(r"\{[A-Za-z_]+\}", "{}", path)


def _app_operations(app) -> set[tuple[str, str]]:
    operations = set()
    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith(API_PREFIX):
            continue
        path = _normalise(rule.rule[len(API_PREFIX) :])
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            operations.add((path, method.lower()))
    return operations


def _spec_operations(spec) -> set[tuple[str, str]]:
    return {
        (_normalise(path), method)
        for path, item in spec["paths"].items()
        for method in item
        if method in HTTP_METHODS
    }


def test_every_route_is_documented(test_app, spec):
    """Each API route/method has an OpenAPI operation."""
    assert _app_operations(test_app) - _spec_operations(spec) == set()


def test_every_documented_operation_exists(test_app, spec):
    """Each OpenAPI operation matches a live route/method."""
    assert _spec_operations(spec) - _app_operations(test_app) == set()


def _refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def test_every_ref_resolves(spec):
    """No dangling ``$ref``."""
    for ref in set(_refs(spec)):
        assert ref.startswith("#/"), ref
        node = spec
        for part in ref[2:].split("/"):
            assert part in node, f"unresolved {ref}"
            node = node[part]


def test_component_schemas_carry_an_example(spec):
    """Object schemas document a response example (Swagger renders it)."""
    missing = [
        name
        for name, schema in spec["components"]["schemas"].items()
        if "example" not in schema and "allOf" not in schema
    ]
    assert missing == []


def test_every_operation_documents_a_success_response(spec):
    """Each operation lists at least one 2xx response (3xx for the login redirects)."""
    for path, item in spec["paths"].items():
        for method, operation in item.items():
            if method not in HTTP_METHODS:
                continue
            assert any(str(code)[0] in "23" for code in operation["responses"]), (path, method)
