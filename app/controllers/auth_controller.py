# app/controllers/auth_controller.py
# ─────────────────────────────────────────────────────────
# CONTROLLER en MVC: recibe peticiones HTTP, valida,
# llama al servicio correspondiente y retorna respuesta.
# No tiene lógica de negocio — solo coordina.
#
# Principio SOLID: Single Responsibility — solo maneja
# autenticación (login, registro, token).
# ─────────────────────────────────────────────────────────
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity, get_jwt
from app.models.user import User
from app.models.role import Role
from app.services.user_service import UserService

auth_bp = Blueprint("auth", __name__)
user_service = UserService()


@auth_bp.route("/ping")
def ping():
    return jsonify({"message": "auth ok"})


@auth_bp.route("/register", methods=["POST"])
def register():
    """
    Registra un nuevo usuario.
    Solo admins pueden crear otros admins.
    """
    data = request.get_json()

    if not data or not all(k in data for k in ["username", "email", "password"]):
        return jsonify({"error": "username, email y password son requeridos"}), 400

    try:
        user = user_service.run(
            action   = "create",
            username = data["username"],
            email    = data["email"],
            password = data["password"],
            role     = data.get("role", "user"),  # por defecto "user",
        )
        return jsonify({"message": "Usuario creado", "user": user, "ip_address": request.remote_addr}), 201

    except ValueError as e:
        return jsonify({"error": str(e)}), 409


@auth_bp.route("/login", methods=["POST"])
def login():
    """
    Autentica un usuario y retorna un JWT.
    El token incluye el rol para control de acceso.
    """
    data = request.get_json()

    if not data or not all(k in data for k in ["username", "password"]):
        return jsonify({"error": "username y password requeridos"}), 400

    user = User.query.filter_by(username=data["username"]).first()

    if not user or not user.check_password(data["password"]):
        return jsonify({"error": "Credenciales incorrectas"}), 401

    if not user.active:
        return jsonify({"error": "Usuario inactivo"}), 403

    # El token lleva identity=user_id y claims adicionales (rol)
    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role.name}
    )

    return jsonify({
        "access_token": access_token,
        "user": user.to_dict(),
        "ip_address": request.remote_addr
    }), 200


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    """Retorna el usuario autenticado actual."""
    user_id = get_jwt_identity()
    user    = User.find_by_id(int(user_id))
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify(user.to_dict()), 200