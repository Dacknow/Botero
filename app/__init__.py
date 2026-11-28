# app/__init__.py
# ─────────────────────────────────────────────────────────
# Factory pattern: create_app() crea la aplicación Flask.
# Principio SOLID: Dependency Inversion — los módulos
# dependen de abstracciones (db, jwt) no de instancias concretas.
# ─────────────────────────────────────────────────────────
from datetime import datetime
import traceback
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager


# Instancias globales — se inicializan sin app (patrón Flask)
db  = SQLAlchemy()
jwt = JWTManager()


def create_app():
    app = Flask(
        __name__,
        static_folder="views/static",
        static_url_path="/static",
        template_folder="views/templates",
    )
    app.config.from_object("config.Config")

    db.init_app(app)
    jwt.init_app(app)

    # Callback para bloquear tokens revocados o desconocidos
    from app.models.session import Session

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        jti = jwt_payload.get("jti")
        if not jti:
            return True
        session = Session.query.filter_by(jti=jti).first()
        if not session or session.revoked:
            return True
        if session.expires_at and session.expires_at < datetime.utcnow():
            return True
        return False

    with app.app_context():
        # ── Importar TODOS los modelos antes de create_all ──
        from app.models.user            import User
        from app.models.role            import Role
        from app.models.permission      import Permission
        from app.models.audit_log       import AuditLog
        from app.models.asset           import Asset
        from app.models.price           import Price
        from app.models.strategy        import Strategy
        from app.models.backtets_result import BacktestResult
        from app.models.portfolio       import Portfolio, Position, PortfolioOrder, EquityHistory
        from app.models.session         import Session

        db.create_all()
        _seed_roles()

    # Registrar blueprints
    from app.controllers.auth_controller      import auth_bp
    from app.controllers.user_controller      import user_bp
    from app.controllers.role_controller      import role_bp
    from app.controllers.audit_controller     import audit_bp
    from app.controllers.portfolio_controller import portfolio_bp
    from app.controllers.signals_controller   import signals_bp
    from app.controllers.views_controller     import views_bp
    from app.controllers.backtest_controller  import backtest_bp

    app.register_blueprint(auth_bp,      url_prefix="/auth")
    app.register_blueprint(user_bp,      url_prefix="/users")
    app.register_blueprint(role_bp,      url_prefix="/roles")
    app.register_blueprint(audit_bp,     url_prefix="/audit")
    app.register_blueprint(portfolio_bp, url_prefix="/portfolio")
    app.register_blueprint(signals_bp,   url_prefix="/signals")
    app.register_blueprint(backtest_bp,  url_prefix="/backtest")
    app.register_blueprint(views_bp,     url_prefix="/")

    # Event Bus listeners
    from app.events.event_bus     import event_bus
    from app.services.audit_service import AuditService

    audit_svc = AuditService()
    audit_svc.register_listeners()

    def on_user_created(event):
        print(f"  [Listener] Nuevo usuario: {event['data']['username']}")

    def on_regime_changed(event):
        print(f"  [Listener] Régimen: {event['data']['regime']}")

    event_bus.subscribe("user_service.user_created",   on_user_created)
    event_bus.subscribe("regime_service.regime_changed", on_regime_changed)

    @app.errorhandler(500)
    def handle_500(e):
        payload = {"error": "Internal Server Error"}
        if app.debug:
            payload["detail"] = traceback.format_exc()
        return payload, 500

    return app


def _seed_roles():
    from app.models.role import Role
    from app.models.permission import Permission

    permisos_base = [
        ("users.read",              "Ver usuarios"),
        ("users.create",            "Crear usuarios"),
        ("users.update",            "Editar usuarios"),
        ("users.delete",            "Eliminar usuarios"),
        ("roles.create",            "Crear roles"),
        ("roles.update",            "Editar roles"),
        ("roles.delete",            "Eliminar roles"),
        ("roles.assign_permission", "Asignar permisos a roles"),
        ("permissions.create",      "Crear permisos"),
        ("portfolio.read",          "Ver portafolio"),
        ("portfolio.write",         "Modificar portafolio"),
        ("backtest.run",            "Ejecutar backtests"),
        ("audit.read",              "Ver auditoría"),
    ]

    perms = {}
    for name, desc in permisos_base:
        p = Permission.query.filter_by(name=name).first()
        if not p:
            p = Permission.create(name=name, description=desc)
        perms[name] = p

    # 1. Rol admin: todos los permisos
    admin = Role.query.filter_by(name="admin").first()
    if not admin:
        admin = Role.create(name="admin")
        admin.permissions = list(perms.values())
        print("  Rol admin creado con todos los permisos")

    # 2. Rol user: gestión de portafolios
    user_role = Role.query.filter_by(name="user").first()
    if not user_role:
        user_role = Role.create(name="user")
    user_role.permissions = [
        perms["portfolio.read"],
        perms["portfolio.write"],
    ]

    # 3. Rol analista: ejecución de backtests y lectura de portafolio
    analyst_role = Role.query.filter_by(name="analista").first()
    if not analyst_role:
        analyst_role = Role.create(name="analista")
    analyst_role.permissions = [
        perms["backtest.run"],
        perms["portfolio.read"],
    ]

    db.session.commit()