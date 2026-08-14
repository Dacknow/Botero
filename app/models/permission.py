# app/models/permission.py
# ─────────────────────────────────────────────────────────
# HERENCIA + METAPROGRAMACIÓN:
# Permission hereda CRUDMixin igual que User y Role.
# La metaclase de SQLAlchemy descubre __tablename__ y
# las columnas en tiempo de ejecución — metaprogramación
# implícita del ORM.
# ─────────────────────────────────────────────────────────
from app import db
from app.models.base import CRUDMixin

# Tabla de unión N:N entre roles y permisos
# Un rol puede tener muchos permisos
# Un permiso puede pertenecer a muchos roles
roles_permissions = db.Table(
    "roles_permissions",
    db.Column("role_id",       db.Integer, db.ForeignKey("roles.id"),       primary_key=True),
    db.Column("permission_id", db.Integer, db.ForeignKey("permissions.id"), primary_key=True),
)


class Permission(db.Model, CRUDMixin):
    """
    Permiso granular del sistema.
    Formato: "entidad.accion" — ej: "users.delete", "portfolio.read"
    Esto permite control de acceso fino sin depender solo del rol.
    """
    __tablename__ = "permissions"

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255))

    def __repr__(self):
        return f"<Permission {self.name}>"