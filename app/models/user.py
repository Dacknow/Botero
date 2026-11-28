# app/models/user.py
# ─────────────────────────────────────────────────────────
# Modelo User — tabla de usuarios con roles.
# POLIMORFISMO: to_dict() se comporta diferente aquí
# porque sobreescribimos el método de CRUDMixin para
# excluir el password hash de la respuesta.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash 
from app import db
from app.models.base import CRUDMixin


class User(db.Model, CRUDMixin):
    __tablename__ = "users"

    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(80), unique=True, nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    active     = db.Column(db.Boolean, default=True)

    # Clave foránea al rol
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    role    = db.relationship("Role", back_populates="users")

    def set_password(self, raw_password):
        """Hashea el password — nunca guardamos texto plano."""
        self.password = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        """Verifica el password contra el hash guardado."""
        return check_password_hash(self.password, raw_password) 

    def to_dict(self):
        """
        POLIMORFISMO: sobreescribimos to_dict() de CRUDMixin.
        El mismo método se llama igual pero hace algo distinto
        aquí — excluye el campo password por seguridad.
        """
        return {
            "id":         self.id,
            "username":   self.username,
            "email":      self.email,
            "role":       self.role.name if self.role else None,
            "created_at": str(self.created_at),
            "active":     self.active,
        }

    def __repr__(self):
        return f"<User {self.username}>"