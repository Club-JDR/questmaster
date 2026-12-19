"""The templates of the admins' common tasks (admins only, as the todo)."""

from flask import Blueprint, jsonify

from core.services.todo_template import TodoTemplateService
from qm.api.auth import api_admin_required, not_while_viewing_as
from qm.api.schemas import load_json_body, todo_template_schema

todo_templates_bp = Blueprint("api_todo_templates", __name__)

template_service = TodoTemplateService()


@todo_templates_bp.route("/todo-templates/", methods=["GET"])
@api_admin_required
def list_todo_templates():
    """List the templates.

    Returns:
        JSON list, by name.
    """
    return jsonify([template.to_dict() for template in template_service.get_all()])


@todo_templates_bp.route("/todo-templates/", methods=["POST"])
@api_admin_required
@not_while_viewing_as
def create_todo_template():
    """Create a template.

    Returns:
        The template, 201.
    """
    data = load_json_body(todo_template_schema)
    return jsonify(template_service.create(data).to_dict()), 201


@todo_templates_bp.route("/todo-templates/<int:template_id>/", methods=["GET"])
@api_admin_required
def get_todo_template(template_id):
    """Get a template.

    Args:
        template_id: The template.

    Returns:
        The template.
    """
    return jsonify(template_service.get(template_id).to_dict())


@todo_templates_bp.route("/todo-templates/<int:template_id>/", methods=["PATCH"])
@api_admin_required
@not_while_viewing_as
def update_todo_template(template_id):
    """Change a template.

    Args:
        template_id: The template.

    Returns:
        The template.
    """
    changes = load_json_body(todo_template_schema, partial=True)
    return jsonify(template_service.update(template_id, changes).to_dict())


@todo_templates_bp.route("/todo-templates/<int:template_id>/", methods=["DELETE"])
@api_admin_required
@not_while_viewing_as
def delete_todo_template(template_id):
    """Delete a template; the tasks it filled stay as they are.

    Args:
        template_id: The template.

    Returns:
        Nothing, 204.
    """
    template_service.delete(template_id)
    return "", 204
