# app/services/user_service.py
# ─────────────────────────────────────────────────────────
# POLIMORFISMO EN ACCIÓN:
# UserService hereda de BaseService e implementa
# execute() y validate() con su propia lógica.
# El método run() del padre funciona igual para todos
# los servicios — eso es polimorfismo.
# ─────────────────────────────────────────────────────────
from app.services.base_service import BaseService
from app.models.user import User
from app.models.role import Role
from sqlalchemy.exc import IntegrityError


class ConflictError(Exception):
    """Señala problemas de integridad (conflictos) en operaciones CRUD."""
    pass


class UserService(BaseService):
    """
    Microservicio de usuarios.
    Hereda: __init__, emit_event, run → de BaseService
    Implementa: execute, validate → lógica propia
    """

    service_name = "user_service"

    def validate(self, **kwargs) -> bool:
        """
        POLIMORFISMO: sobreescribe validate() de BaseService.
        Valida que username y email no estén duplicados.
        """
        action = kwargs.get("action")

        if action == "create":
            username = kwargs.get("username")
            email    = kwargs.get("email")
            if User.query.filter_by(username=username).first():
                raise ValueError(f"Username '{username}' ya existe")
            if User.query.filter_by(email=email).first():
                raise ValueError(f"Email '{email}' ya existe")

        return True

    def execute(self, **kwargs):
        """
        POLIMORFISMO: sobreescribe execute() de BaseService.
        Despacha la acción CRUD según el parámetro 'action'.
        """
        action = kwargs.get("action")

        if action == "create":
            return self._create_user(**kwargs)
        elif action == "read":
            return self._read_user(**kwargs)
        elif action == "update":
            return self._update_user(**kwargs)
        elif action == "delete":
            return self._delete_user(**kwargs)
        elif action == "list":
            return self._list_users()
        else:
            raise ValueError(f"Acción desconocida: {action}")

    def _create_user(self, **kwargs):
        role = Role.query.filter_by(
            name=kwargs.get("role", "user")
        ).first()
        user = User(
            username=kwargs["username"],
            email=kwargs["email"],
            role=role
        )
        # Establecer estado 'active' si se pasó en payload (por defecto True)
        if "active" in kwargs:
            user.active = bool(kwargs.get("active"))

        user.set_password(kwargs["password"])
        from app import db
        db.session.add(user)
        db.session.commit()

        # Emitir evento — otros servicios pueden reaccionar
        self.emit_event("user_created", {
            "user_id":  user.id,
            "username": user.username,
            "role":     role.name,
        })
        return user.to_dict()

    def _read_user(self, **kwargs):
        user = User.find_by_id(kwargs["user_id"])
        if not user:
            raise ValueError("Usuario no encontrado")
        return user.to_dict()

    def _update_user(self, **kwargs):
        """Actualizar usuario: permite cambiar email, username, password, role y active.
        Password se hashea correctamente; role se resuelve por nombre.
        Se detecta cambio en el estado 'active' para emitir eventos específicos.
        """
        user_id = kwargs.pop("user_id")
        kwargs.pop("action", None)
        user = User.find_by_id(user_id)
        if not user:
            raise ValueError("Usuario no encontrado")

        # Detectar estado previo para eventos específicos
        old_active = getattr(user, "active", True)

        # Manejar password explícitamente (hashear)
        if "password" in kwargs and kwargs["password"]:
            user.set_password(kwargs.pop("password"))

        # Manejar role si se proporciona (por nombre)
        if "role" in kwargs and kwargs["role"]:
            role_name = kwargs.pop("role")
            role = Role.query.filter_by(name=role_name).first()
            if not role:
                raise ValueError(f"Rol '{role_name}' no encontrado")
            user.role = role

        # Actualizar otros campos permitidos
        for key, value in kwargs.items():
            if hasattr(user, key):
                setattr(user, key, value)

        from app import db
        db.session.commit()

        # Emitir eventos: si cambió 'active' emitir user_activated/user_deactivated
        new_active = getattr(user, "active", True)
        if old_active != new_active:
            if new_active:
                self.emit_event("user_activated", {"user_id": user_id, "username": user.username})
            else:
                self.emit_event("user_deactivated", {"user_id": user_id, "username": user.username})
        else:
            # Emitir evento enriquecido con username para actualizaciones genéricas
            self.emit_event("user_updated", {"user_id": user_id, "username": user.username})
        return user.to_dict()

    def _delete_user(self, **kwargs):
        user = User.find_by_id(kwargs["user_id"])
        if not user:
            raise ValueError("Usuario no encontrado")
        username = user.username
        try:
            deleted = User.delete(kwargs["user_id"])
        except IntegrityError as e:
            # Rollback para dejar la sesión limpia
            from app import db
            db.session.rollback()
            # Emitir evento de error podríamos, pero simplemente informar
            raise ConflictError(
                "No se puede eliminar el usuario porque existen registros dependientes (p.ej. auditoría).\n"
                "Desactiva el usuario en su lugar o elimina primero los registros relacionados."
            )

        if not deleted:
            raise ValueError("Usuario no encontrado")
        self.emit_event("user_deleted", {"user_id": kwargs["user_id"], "username": username})
        return {"deleted": True}

    def _list_users(self):
        return [u.to_dict() for u in User.find_all()]