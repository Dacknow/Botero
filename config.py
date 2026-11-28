# config.py
# ─────────────────────────────────────────────────────────
# Configuración central de la aplicación.
# Principio SOLID: Single Responsibility — solo configura,
# no hace nada más.
# ─────────────────────────────────────────────────────────
from datetime import timedelta
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


class Config:
    # Conexión a MariaDB con utf8mb4 explícito y soporte para variables de entorno
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "mysql+pymysql://root:@localhost/bd_boterov2?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Pool de conexiones resiliente para MariaDB (evita "MySQL server has gone away")
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,      # Verifica que la conexión esté viva antes de usarla
        "pool_recycle": 1800,       # Recicla conexiones cada 30 minutos
        "pool_size": 10,            # Conexiones permanentes en el pool
        "max_overflow": 20,         # Conexiones extra bajo picos de carga (backtests/API)
        "pool_timeout": 30,         # Tiempo máximo de espera por conexión libre
    }

    # Seguridad JWT
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "botero-secret-2024")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)

    # Modo debug controlado por entorno (en False oculta tracebacks en respuestas 500)
    DEBUG = os.environ.get("FLASK_DEBUG", "1") == "1"

    PAPER_TRADER_STATE_PATH = os.environ.get(
        "PAPER_TRADER_STATE_PATH",
        str(PROJECT_ROOT / "data" / "paper_trading" / "trades.json"),
    )