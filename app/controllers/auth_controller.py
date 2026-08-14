# app/controllers/auth_controller.py
# ─────────────────────────────────────────────────────────
# CONTROLLER en MVC: recibe peticiones HTTP, valida,
# llama al servicio correspondiente y retorna respuesta.
# No tiene lógica de negocio — solo coordina.
#
# Principio SOLID: Single Responsibility — solo maneja
# autenticación (login, registro, token).
# ─────────────────────────────────────────────────────────
from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token,
    jwt_required,
    get_jwt_identity,
    get_jwt,
    decode_token,
)
from app.models.user import User
from app.models.role import Role
from app.models.session import Session
from app.services.user_service import UserService
from app import db
from app.events.event_bus import event_bus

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
    Además, crea un registro de sesión persistente con jti y expiración.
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

    # Decodificar token para obtener jti y expiración y persistir sesión
    try:
        decoded = decode_token(access_token)
        jti = decoded.get("jti")
        exp = decoded.get("exp")
        expires_at = datetime.utcfromtimestamp(exp) if exp else None
    except Exception:
        jti = None
        expires_at = None

    # Guardar sesión en BD (no guardar token completo por seguridad)
    if jti:
        Session.create(
            user_id=user.id,
            jti=jti,
            expires_at=expires_at,
            ip_address=request.remote_addr,
            user_agent=request.headers.get("User-Agent"),
        )
        # Emitir evento de login para auditoría
        try:
            event_bus.publish("auth_service.user_logged_in", {
                "user_id": user.id,
                "username": user.username,
                "ip_address": request.remote_addr,
                "jti": jti,
            })
        except Exception as e:
            print(f"  [Auth] Error publicando evento login: {e}")

    return jsonify({
        "access_token": access_token,
        "user": user.to_dict(),
        "ip_address": request.remote_addr
    }), 200


@auth_bp.route("/logout", methods=["POST"])
@jwt_required()
def logout():
    """Revoca la sesión actual marcando el registro correspondiente."""
    jti = get_jwt().get("jti")
    if not jti:
        return jsonify({"error": "Token inválido"}), 400

    session = Session.query.filter_by(jti=jti).first()
    if not session:
        return jsonify({"error": "Sesión no encontrada"}), 404

    session.revoked = True
    db.session.commit()

    # Emitir evento de logout para auditoría
    try:
        event_bus.publish("auth_service.user_logged_out", {
            "user_id": session.user_id,
            "jti": jti,
            "ip_address": request.remote_addr,
        })
    except Exception as e:
        print(f"  [Auth] Error publicando evento logout: {e}")

    return jsonify({"message": "Sesión cerrada"}), 200


@auth_bp.route("/sessions", methods=["GET"])
@jwt_required()
def list_sessions():
    """Lista sesiones del usuario autenticado (incluye revocadas/expiradas).

    Útil para administrar dispositivos/ sesiones activas.
    """
    user_id = get_jwt_identity()
    sessions = Session.query.filter_by(user_id=int(user_id)).all()
    return jsonify([s.to_dict() for s in sessions]), 200


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    """Retorna el usuario autenticado actual."""
    user_id = get_jwt_identity()
    user    = User.find_by_id(int(user_id))
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify(user.to_dict()), 200