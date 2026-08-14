# app/controllers/user_controller.py
# ─────────────────────────────────────────────────────────
# CRUD completo de usuarios con control de roles.
# POLIMORFISMO: user_service.run() llama a execute()
# que se comporta diferente según la acción — el controller
# no sabe ni le importa cómo se implementa cada acción.
#
# Decorador require_role: metaprogramación aplicada
# a control de acceso — una función que envuelve a otra.
# ─────────────────────────────────────────────────────────
from functools import wraps
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app.services.user_service import UserService, ConflictError

user_bp      = Blueprint("users", __name__)
user_service = UserService()


def require_role(*roles):
    """
    METAPROGRAMACIÓN: decorador que verifica el rol del usuario.
    wraps() preserva el nombre y docstring de la función original.
    
    Uso: @require_role("admin") — solo admins pueden acceder.
    Es una función que retorna una función que envuelve a otra
    función — esto es metaprogramación con decoradores.
    """
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            claims    = get_jwt()
            user_role = claims.get("role")
            if user_role not in roles:
                return jsonify({
                    "error": f"Acceso denegado. Se requiere rol: {roles}"
                }), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@user_bp.route("/ping")
def ping():
    return jsonify({"message": "users ok"})


@user_bp.route("/", methods=["GET"])
@require_role("admin")
def list_users():
    """Lista todos los usuarios — solo admins."""
    users = user_service.run(action="list")
    return jsonify(users), 200


@user_bp.route("/", methods=["POST"])
@require_role("admin")
def create_user():
    """Crear un usuario — solo admins pueden usar este endpoint.

    Body esperado: { username, email, password, role }
    """
    data = request.get_json() or {}
    required = ["username", "email", "password"]
    if not all(k in data and data[k] for k in required):
        return jsonify({"error": "username, email y password son requeridos"}), 400
    try:
        user = user_service.run(
            action   = "create",
            username = data["username"],
            email    = data["email"],
            password = data["password"],
            role     = data.get("role", "user"),
        )
        return jsonify(user), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 409


@user_bp.route("/<int:user_id>", methods=["GET"])
@jwt_required()
def get_user(user_id):
    """
    Obtiene un usuario por ID.
    Un user solo puede ver su propio perfil.
    Un admin puede ver cualquiera.
    """
    claims          = get_jwt()
    current_user_id = int(get_jwt_identity())
    role            = claims.get("role")

    if role != "admin" and current_user_id != user_id:
        return jsonify({"error": "Solo puedes ver tu propio perfil"}), 403

    try:
        user = user_service.run(action="read", user_id=user_id)
        return jsonify(user), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@user_bp.route("/<int:user_id>", methods=["PUT"])
@require_role("admin")
def update_user(user_id):
    """Actualiza un usuario — solo admins."""
    data = request.get_json()
    try:
        user = user_service.run(action="update", user_id=user_id, **data)
        return jsonify(user), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@user_bp.route("/<int:user_id>/active", methods=["PATCH"])
@require_role("admin")
def set_active_user(user_id):
    """Activa o desactiva un usuario — solo admins.
    Body: { "active": true | false }
    """
    data = request.get_json() or {}
    if "active" not in data:
        return jsonify({"error": "Campo 'active' es requerido"}), 400
    try:
        user = user_service.run(action="update", user_id=user_id, active=bool(data["active"]))
        return jsonify(user), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": "Error interno al cambiar estado", "detail": str(e)}), 500


@user_bp.route("/<int:user_id>", methods=["DELETE"])
@require_role("admin")
def delete_user(user_id):
    """Elimina un usuario — solo admins."""
    try:
        result = user_service.run(action="delete", user_id=user_id)
        return jsonify(result), 200
    except ConflictError as e:
        return jsonify({"error": str(e)}), 409
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        # Captura genérica para evitar que el debugger devuelva HTML
        return jsonify({"error": "Error interno al eliminar usuario", "detail": str(e)}), 500


@user_bp.route("/events", methods=["GET"])
@require_role("admin")
def get_events():
    """Retorna el log de todos los eventos generados."""
    from app.events.event_bus import event_bus
    return jsonify(event_bus.get_log()), 200