"""Unit tests for core.web.templates (shared Jinja templates loader)."""

from flask import Flask, render_template_string

from core.web.templates import SHARED_TEMPLATES_DIR, register_shared_templates


def test_shared_macros_are_importable_after_registration():
    app = Flask(__name__)
    register_shared_templates(app)
    with app.test_request_context():
        html = render_template_string(
            "{% from 'club/_header.j2' import club_header %}"
            "{% call(slot) club_header('/', 'Appli') %}"
            "{% if slot == 'nav' %}<li>menu</li>{% endif %}"
            "{% endcall %}"
        )
    assert 'data-theme="nuit"' in html
    assert "<span>Appli</span>" in html
    assert "<li>menu</li>" in html


def test_app_templates_keep_priority(tmp_path):
    (tmp_path / "club").mkdir()
    (tmp_path / "club" / "_header.j2").write_text("override", encoding="utf-8")
    app = Flask(__name__, template_folder=str(tmp_path))
    register_shared_templates(app)
    with app.app_context():
        assert app.jinja_env.get_template("club/_header.j2").render() == "override"
    assert (SHARED_TEMPLATES_DIR / "club" / "_header.j2").exists()
