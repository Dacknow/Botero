# app/controllers/decorators.py
# ─────────────────────────────────────────────────────────
# METAPROGRAMACIÓN AVANZADA: dos decoradores reutilizables.
#
# require_role("admin")     — verifica el rol del token JWT
# require_permission("users.delete") — verifica permiso granular
#                             consultando la BD en tiempo real
#
# Los decoradores son funciones que modifican otras funciones
# en tiempo de ejecución — metaprogramación pura en Python.
# ─────────────────────────────────────────────────────────
from functools import wraps
from flask import jsonify
from flask_jwt_extended import jwt_required, get_jwt, get_jwt_identity
from app.models.user import User


def require_role(*roles):
    """
    Decorador de rol — verifica el claim 'role' del JWT.
    Rápido: no consulta la BD, usa el token directamente.

    Uso: @require_role("admin")
    """
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            claims    = get_jwt()
            user_role = claims.get("role")
            if user_role not in roles:
                return jsonify({
                    "error":    "Acceso denegado",
                    "required": list(roles),
                    "yours":    user_role,
                }), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def require_permission(permission_name: str):
    """
    Decorador de permiso granular — consulta la BD para
    verificar si el rol del usuario tiene el permiso.

    Más preciso que require_role: permite que un rol custom
    tenga solo algunos permisos de admin sin ser admin completo.

    Uso: @require_permission("users.delete")
    """
    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            user_id = get_jwt_identity()
            user    = User.find_by_id(int(user_id))

            if not user or not user.role:
                return jsonify({"error": "Usuario sin rol asignado"}), 403

            if not user.role.has_permission(permission_name):
                return jsonify({
                    "error":      "Permiso insuficiente",
                    "required":   permission_name,
                    "your_role":  user.role.name,
                }), 403

            return fn(*args, **kwargs)
        return wrapper
    return decorator