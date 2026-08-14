# app/services/audit_service.py
# ─────────────────────────────────────────────────────────
# PATRÓN OBSERVER aplicado a auditoría:
# AuditService se suscribe a TODOS los eventos del Event Bus
# y los persiste automáticamente en MariaDB.
#
# Los otros servicios no saben que están siendo auditados
# — bajo acoplamiento, principio SOLID.
# ─────────────────────────────────────────────────────────
import json
from app.services.base_service import BaseService
from app.models.audit_log import AuditLog
from app import db


class AuditService(BaseService):
    """
    Microservicio de auditoría.
    Se registra como listener en el Event Bus para
    todos los eventos y los persiste en MariaDB.
    """
    service_name = "audit_service"

    # Mapa evento → (entidad, acción legible)
    EVENT_MAP = {
        "user_service.user_created":          ("User",       "create"),
        "user_service.user_updated":          ("User",       "update"),
        "user_service.user_activated":        ("User",       "activate"),
        "user_service.user_deactivated":      ("User",       "deactivate"),
        "user_service.user_deleted":          ("User",       "delete"),
        "role_service.role_created":          ("Role",       "create"),
        "role_service.role_updated":          ("Role",       "update"),
        "role_service.role_deleted":          ("Role",       "delete"),
        "role_service.permission_created":    ("Permission", "create"),
        "role_service.permission_assigned":   ("Role",       "assign_permission"),
        "role_service.permission_revoked":    ("Role",       "revoke_permission"),
        "momentum_service.signal_generated":  ("Signal",     "generate"),
        "regime_service.regime_changed":      ("Regime",     "detect"),
        # Portfolio and positions
        "portfolio_service.portfolio_created": ("Portfolio",  "create"),
        "portfolio_service.position_opened":   ("Position",   "open"),
        "portfolio_service.position_updated":  ("Position",   "update"),
        "portfolio_service.position_closed":   ("Position",   "close"),
        "portfolio_service.portfolio_deleted": ("Portfolio",  "delete"),
        # Backtest and strategies
        "backtest_services.strategy_created":  ("Strategy",   "create"),
        "backtest_services.backtest_completed": ("Backtest",  "complete"),
        # Prices
        "price_service.prices_saved":          ("Price",      "save"),
        # Auth / sessions
        "auth_service.user_logged_in":         ("Session",    "login"),
        "auth_service.user_logged_out":        ("Session",    "logout"),
    }

    def validate(self, **kwargs) -> bool:
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action", "list")
        if action == "list":
            return self._list_logs(**kwargs)
        if action == "stats":
            return self._get_stats()
        raise ValueError(f"Acción desconocida: {action}")

    def register_listeners(self):
        """
        Suscribe este servicio a todos los eventos del sistema.
        Debe llamarse una vez al iniciar la app.
        """
        for event_name in self.EVENT_MAP:
            self.event_bus.subscribe(event_name, self._on_event)
        print(f"  [AuditService] Escuchando {len(self.EVENT_MAP)} tipos de eventos")

    def _on_event(self, event: dict):
        """
        Callback que se ejecuta cada vez que ocurre un evento.
        Persiste el evento como AuditLog en MariaDB.
        """
        event_name = event["name"]
        data       = event.get("data", {})
        entity, action = self.EVENT_MAP.get(event_name, ("Unknown", event_name))

        # Extraer user_id y username del payload si están disponibles
        user_id  = data.get("user_id")
        username = data.get("username", "system")
        entity_id = str(
            data.get("user_id") or
            data.get("role_id") or
            data.get("portfolio_id") or ""
        )

        try:
            with db.session.begin_nested():
                AuditLog.create(
                    user_id    = user_id,
                    username   = username,
                    action     = action,
                    entity     = entity,
                    entity_id  = entity_id,
                    detail     = json.dumps(data),
                    status     = "success",
                    ip_address = data.get("ip_address", "internal"),
                )
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"  [AuditService] Error al persistir evento: {e}")

    def _list_logs(self, **kwargs):
        """Lista logs con filtros opcionales."""
        query = AuditLog.query.order_by(AuditLog.timestamp.desc())

        if kwargs.get("entity"):
            query = query.filter_by(entity=kwargs["entity"])
        if kwargs.get("username"):
            query = query.filter_by(username=kwargs["username"])
        # ← Fix: usar "action_filter" en vez de "action" para no
        #   colisionar con el dispatcher de execute()
        if kwargs.get("action_filter"):
            query = query.filter_by(action=kwargs["action_filter"])

        limit = int(kwargs.get("limit", 50))
        return [log.to_dict() for log in query.limit(limit).all()]

    def _get_stats(self):
        """Estadísticas agregadas de auditoría."""
        from sqlalchemy import func
        stats = db.session.query(
            AuditLog.entity,
            AuditLog.action,
            func.count(AuditLog.id).label("count")
        ).group_by(AuditLog.entity, AuditLog.action).all()

        return [
            {"entity": s.entity, "action": s.action, "count": s.count}
            for s in stats
        ]