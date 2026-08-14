# app/models/role.py
# ─────────────────────────────────────────────────────────
# Modelo Role — representa los roles del sistema.
# Hereda CRUDMixin: obtiene save/delete/find gratis.
# ─────────────────────────────────────────────────────────
# app/models/role.py — versión actualizada

from app import db
from app.models.base import CRUDMixin
from app.models.permission import roles_permissions


class Role(db.Model, CRUDMixin):
    __tablename__ = "roles"

    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)

    # Relación con usuarios
    users = db.relationship("User", back_populates="role")

    # Relación N:N con permisos via tabla de unión
    permissions = db.relationship(
        "Permission",
        secondary=roles_permissions,
        backref="roles"
    )

    def has_permission(self, permission_name: str) -> bool:
        """
        Verifica si este rol tiene un permiso específico.
        POLIMORFISMO: cada rol responde igual a esta pregunta
        pero con su propio conjunto de permisos.
        """
        return any(p.name == permission_name for p in self.permissions)

    def to_dict(self):
        """
        POLIMORFISMO: sobreescribe to_dict() de CRUDMixin
        para incluir los permisos del rol.
        """
        return {
            "id":          self.id,
            "name":        self.name,
            "permissions": [p.name for p in self.permissions],
        }

    def __repr__(self):
        return f"<Role {self.name}>"