# app/controllers/audit_controller.py
# ─────────────────────────────────────────────────────────
# Controller de auditoría — solo lectura.
# Solo admins con permiso "audit.read" pueden acceder.
# ─────────────────────────────────────────────────────────
from flask import Blueprint, request, jsonify
from app.controllers.decorators import require_permission
from app.services.audit_service import AuditService

audit_bp      = Blueprint("audit", __name__)
audit_service = AuditService()


@audit_bp.route("/", methods=["GET"])
@require_permission("audit.read")
def list_logs():
    """
    Lista los logs de auditoría con filtros opcionales.
    Query params: entity, username, action, limit
    """
    logs = audit_service.run(
        action   = "list",
        entity   = request.args.get("entity"),
        username = request.args.get("username"),
        action_filter = request.args.get("action"),
        limit    = int(request.args.get("limit", 50)),
    )
    return jsonify(logs), 200


@audit_bp.route("/stats", methods=["GET"])
@require_permission("audit.read")
def get_stats():
    """Estadísticas agregadas — cuántas acciones por entidad."""
    return jsonify(audit_service.run(action="stats")), 200