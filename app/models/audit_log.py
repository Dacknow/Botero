# app/models/audit_log.py
# ─────────────────────────────────────────────────────────
# AUDITORÍA: registro inmutable de cada acción del sistema.
# Cada vez que un servicio emite un evento, el AuditService
# lo escucha y lo persiste aquí automáticamente.
#
# HERENCIA: AuditLog hereda CRUDMixin pero sobreescribe
# delete() para hacerlo inmutable — los logs no se borran.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class AuditLog(db.Model, CRUDMixin):
    __tablename__ = "audit_logs"

    id          = db.Column(db.Integer, primary_key=True)
    # Quién hizo la acción
    user_id     = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    username    = db.Column(db.String(80))
    # Qué hizo
    action      = db.Column(db.String(100), nullable=False)
    entity      = db.Column(db.String(100))   # "User", "Role", etc.
    entity_id   = db.Column(db.String(50))    # ID del objeto afectado
    # Detalle del evento en JSON
    detail      = db.Column(db.Text)
    # Resultado
    status      = db.Column(db.String(20), default="success")  # success / error
    # Contexto técnico
    ip_address  = db.Column(db.String(45))
    timestamp   = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    # POLIMORFISMO: sobreescribe delete() para hacerlo inmutable
    @classmethod
    def delete(cls, id):
        """
        Los logs de auditoría son INMUTABLES.
        Sobreescribimos delete() de CRUDMixin para
        impedirlo — esto es polimorfismo aplicado a seguridad.
        """
        raise PermissionError("Los registros de auditoría no se pueden eliminar")

    def to_dict(self):
        return {
            "id":         self.id,
            "user_id":    self.user_id,
            "username":   self.username,
            "action":     self.action,
            "entity":     self.entity,
            "entity_id":  self.entity_id,
            "detail":     self.detail,
            "status":     self.status,
            "ip_address": self.ip_address,
            "timestamp":  str(self.timestamp),
        }

    def __repr__(self):
        return f"<AuditLog {self.action} by {self.username}>"