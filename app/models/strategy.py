# app/models/strategy.py
# ─────────────────────────────────────────────────────────
# Modelo Strategy — configuración persistida de una estrategia.
# Guarda los parámetros en JSON para máxima flexibilidad.
# ─────────────────────────────────────────────────────────
import json
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Strategy(db.Model, CRUDMixin):
    __tablename__ = "strategies"

    id          = db.Column(db.Integer,  primary_key=True)
    name        = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    # Configuración en JSON — flexible, no necesita columnas fijas
    # Ej: {"use_regime": true, "use_vol_target": true, "top_n": 3}
    config      = db.Column(db.Text,     nullable=False, default="{}")
    created_by  = db.Column(db.Integer,  db.ForeignKey("users.id"))
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    active      = db.Column(db.Boolean,  default=True)

    # Relación con resultados de backtest
    backtest_results = db.relationship("BacktestResult", back_populates="strategy")

    def get_config(self) -> dict:
        """Deserializa el JSON de configuración."""
        return json.loads(self.config)

    def set_config(self, config: dict):
        """Serializa la configuración a JSON."""
        self.config = json.dumps(config)

    def to_dict(self):
        return {
            "id":          self.id,
            "name":        self.name,
            "description": self.description,
            "config":      self.get_config(),
            "created_by":  self.created_by,
            "created_at":  str(self.created_at),
            "active":      self.active,
        }