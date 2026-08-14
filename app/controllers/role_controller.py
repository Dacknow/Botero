# app/controllers/role_controller.py
from flask import Blueprint, request, jsonify
from app.controllers.decorators import require_role, require_permission
from app.services.role_service import RoleService

role_bp      = Blueprint("roles", __name__)
role_service = RoleService()


# ── CRUD Roles ───────────────────────────────────────────

@role_bp.route("/", methods=["GET"])
@require_role("admin")
def list_roles():
    """Lista todos los roles con sus permisos."""
    return jsonify(role_service.run(action="list_roles")), 200


@role_bp.route("/<int:role_id>", methods=["GET"])
@require_role("admin")
def get_role(role_id):
    try:
        return jsonify(role_service.run(action="get_role", role_id=role_id)), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@role_bp.route("/", methods=["POST"])
@require_permission("roles.create")
def create_role():
    data = request.get_json()
    if not data or "name" not in data:
        return jsonify({"error": "name es requerido"}), 400
    try:
        return jsonify(role_service.run(action="create_role", **data)), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 409


@role_bp.route("/<int:role_id>", methods=["PUT"])
@require_permission("roles.update")
def update_role(role_id):
    data = request.get_json()
    try:
        return jsonify(role_service.run(
            action="update_role", role_id=role_id, **data
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@role_bp.route("/<int:role_id>", methods=["DELETE"])
@require_permission("roles.delete")
def delete_role(role_id):
    try:
        return jsonify(role_service.run(
            action="delete_role", role_id=role_id
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


# ── CRUD Permisos ────────────────────────────────────────

@role_bp.route("/permissions", methods=["GET"])
@require_role("admin")
def list_permissions():
    return jsonify(role_service.run(action="list_permissions")), 200


@role_bp.route("/permissions", methods=["POST"])
@require_permission("permissions.create")
def create_permission():
    data = request.get_json()
    if not data or "name" not in data:
        return jsonify({"error": "name es requerido"}), 400
    try:
        return jsonify(role_service.run(
            action="create_permission", **data
        )), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 409


@role_bp.route("/<int:role_id>/permissions", methods=["POST"])
@require_permission("roles.assign_permission")
def assign_permission(role_id):
    """Asigna un permiso existente a un rol."""
    data = request.get_json()
    if not data or "permission_name" not in data:
        return jsonify({"error": "permission_name es requerido"}), 400
    try:
        return jsonify(role_service.run(
            action           = "assign_permission",
            role_id          = role_id,
            permission_name  = data["permission_name"],
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@role_bp.route("/<int:role_id>/permissions/<permission_name>", methods=["DELETE"])
@require_permission("roles.assign_permission")
def revoke_permission(role_id, permission_name):
    """Revoca un permiso de un rol."""
    try:
        return jsonify(role_service.run(
            action          = "revoke_permission",
            role_id         = role_id,
            permission_name = permission_name,
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400