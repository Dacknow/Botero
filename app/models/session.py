# app/models/session.py
# ─────────────────────────────────────────────────────────
# Modelo Session — persiste sesiones activas del usuario.
# Sigue el patrón CRUDMixin usado por otros modelos.
# Guardamos jti (identificador del JWT), expiración y meta
# (ip, user-agent) para permitir revocar y listar sesiones.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Session(db.Model, CRUDMixin):
    __tablename__ = "sessions"

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    jti        = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(256), nullable=True)
    revoked    = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "jti": self.jti,
            "created_at": str(self.created_at),
            "expires_at": str(self.expires_at) if self.expires_at else None,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "revoked": self.revoked,
        }
