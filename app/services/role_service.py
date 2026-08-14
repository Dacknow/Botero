# app/services/role_service.py
# ─────────────────────────────────────────────────────────
# HERENCIA: RoleService hereda de BaseService.
# Mismo contrato (execute, validate, run) — lógica distinta.
# SOLID — Open/Closed: agregar un nuevo tipo de permiso
# no modifica este servicio, solo se inserta en la BD.
# ─────────────────────────────────────────────────────────
from app.services.base_service import BaseService
from app.models.role import Role
from app.models.permission import Permission
from app import db


class RoleService(BaseService):

    service_name = "role_service"

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "create_role":
            if Role.query.filter_by(name=kwargs.get("name")).first():
                raise ValueError(f"Rol '{kwargs['name']}' ya existe")
        if action == "create_permission":
            if Permission.query.filter_by(name=kwargs.get("name")).first():
                raise ValueError(f"Permiso '{kwargs['name']}' ya existe")
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action")
        dispatch = {
            "create_role":         self._create_role,
            "list_roles":          self._list_roles,
            "get_role":            self._get_role,
            "update_role":         self._update_role,
            "delete_role":         self._delete_role,
            "create_permission":   self._create_permission,
            "list_permissions":    self._list_permissions,
            "assign_permission":   self._assign_permission,
            "revoke_permission":   self._revoke_permission,
        }
        handler = dispatch.get(action)
        if not handler:
            raise ValueError(f"Acción desconocida: {action}")
        return handler(**kwargs)

    # ── Roles ────────────────────────────────────────────

    def _create_role(self, **kwargs):
        role = Role.create(name=kwargs["name"])
        self.emit_event("role_created", {"role_id": role.id, "name": role.name})
        return role.to_dict()

    def _list_roles(self, **kwargs):
        return [r.to_dict() for r in Role.find_all()]

    def _get_role(self, **kwargs):
        role = Role.find_by_id(kwargs["role_id"])
        if not role:
            raise ValueError("Rol no encontrado")
        return role.to_dict()

    def _update_role(self, **kwargs):
        role = Role.find_by_id(kwargs["role_id"])
        if not role:
            raise ValueError("Rol no encontrado")
        role.name = kwargs.get("name", role.name)
        db.session.commit()
        self.emit_event("role_updated", {"role_id": role.id})
        return role.to_dict()

    def _delete_role(self, **kwargs):
        role = Role.find_by_id(kwargs["role_id"])
        if not role:
            raise ValueError("Rol no encontrado")
        if role.name in ("admin", "user"):
            raise ValueError("No se pueden eliminar los roles base del sistema")
        db.session.delete(role)
        db.session.commit()
        self.emit_event("role_deleted", {"role_id": kwargs["role_id"]})
        return {"deleted": True}

    # ── Permisos ─────────────────────────────────────────

    def _create_permission(self, **kwargs):
        perm = Permission.create(
            name        = kwargs["name"],
            description = kwargs.get("description", "")
        )
        self.emit_event("permission_created", {"name": perm.name})
        return perm.to_dict()

    def _list_permissions(self, **kwargs):
        return [p.to_dict() for p in Permission.find_all()]

    def _assign_permission(self, **kwargs):
        """Asigna un permiso a un rol — relación N:N."""
        role = Role.find_by_id(kwargs["role_id"])
        perm = Permission.query.filter_by(name=kwargs["permission_name"]).first()
        if not role:
            raise ValueError("Rol no encontrado")
        if not perm:
            raise ValueError(f"Permiso '{kwargs['permission_name']}' no existe")
        if perm in role.permissions:
            raise ValueError("El rol ya tiene ese permiso")
        role.permissions.append(perm)
        db.session.commit()
        self.emit_event("permission_assigned", {
            "role": role.name, "permission": perm.name
        })
        return role.to_dict()

    def _revoke_permission(self, **kwargs):
        """Revoca un permiso de un rol."""
        role = Role.find_by_id(kwargs["role_id"])
        perm = Permission.query.filter_by(name=kwargs["permission_name"]).first()
        if not role or not perm:
            raise ValueError("Rol o permiso no encontrado")
        if perm not in role.permissions:
            raise ValueError("El rol no tiene ese permiso")
        role.permissions.remove(perm)
        db.session.commit()
        self.emit_event("permission_revoked", {
            "role": role.name, "permission": perm.name
        })
        return role.to_dict()