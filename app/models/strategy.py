# app/models/strategy.py
# ─────────────────────────────────────────────────────────
# Modelo Strategy — configuración persistida de una estrategia.
# Guarda los parámetros en JSON para máxima flexibilidad.
# ─────────────────────────────────────────────────────────
# app/models/strategy.py
import json
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Strategy(db.Model, CRUDMixin):
    __tablename__ = "strategies"

    id          = db.Column(db.Integer, primary_key=True)
    name        = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    config      = db.Column(db.JSON, nullable=False, default=dict)
    created_by  = db.Column(db.Integer, db.ForeignKey("users.id"))
    created_at  = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    active      = db.Column(db.Boolean, nullable=False, default=True)

    backtest_results = db.relationship("BacktestResult", back_populates="strategy")
    orders           = db.relationship("PortfolioOrder", back_populates="strategy_rel")

    def get_config(self) -> dict:
        if isinstance(self.config, str):
            return json.loads(self.config)
        return self.config or {}

    def set_config(self, config: dict):
        self.config = config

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