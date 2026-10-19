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
    # Conexión a MariaDB — ajusta usuario y contraseña
    SQLALCHEMY_DATABASE_URI = (
        "mysql+pymysql://root:@localhost/botero_mvc"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = "botero-secret-2024"  # cambia en producción
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)
    PAPER_TRADER_STATE_PATH = os.environ.get(
        "PAPER_TRADER_STATE_PATH",
        str(PROJECT_ROOT / "data" / "paper_trading" / "trades.json"),
    )