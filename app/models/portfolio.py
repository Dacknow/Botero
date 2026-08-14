# app/models/portfolio.py
# ─────────────────────────────────────────────────────────
# Modelos Portfolio, Position y EquityHistory.
# Relación: un Portfolio tiene muchas Positions y
# un historial de Equity diario.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Portfolio(db.Model, CRUDMixin):
    __tablename__ = "portfolios"

    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name         = db.Column(db.String(100), nullable=False)
    initial_cash = db.Column(db.Float,   default=1000.0)
    cash         = db.Column(db.Float,   default=1000.0)
    mode         = db.Column(db.String(20), default="paper")  # paper / live
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    active       = db.Column(db.Boolean,  default=True)

    # Relaciones
    positions      = db.relationship("Position",      back_populates="portfolio",
                                     cascade="all, delete-orphan")
    equity_history = db.relationship("EquityHistory", back_populates="portfolio",
                                     cascade="all, delete-orphan")

    @property
    def positions_value(self):
        """Suma el valor actual de todas las posiciones."""
        return sum(p.current_value for p in self.positions)

    @property
    def total_equity(self):
        return self.cash + self.positions_value

    def to_dict(self):
        return {
            "id":              self.id,
            "user_id":         self.user_id,
            "name":            self.name,
            "initial_cash":    self.initial_cash,
            "cash":            round(self.cash, 2),
            "positions_value": round(self.positions_value, 2),
            "total_equity":    round(self.total_equity, 2),
            "mode":            self.mode,
            "created_at":      str(self.created_at),
        }


class Position(db.Model, CRUDMixin):
    __tablename__ = "positions"

    id           = db.Column(db.Integer, primary_key=True)
    portfolio_id = db.Column(db.Integer, db.ForeignKey("portfolios.id"), nullable=False)
    symbol       = db.Column(db.String(20), nullable=False)
    units        = db.Column(db.Float,   default=0.0)
    avg_price    = db.Column(db.Float,   default=0.0)
    opened_at    = db.Column(db.DateTime, default=datetime.utcnow)

    portfolio    = db.relationship("Portfolio", back_populates="positions")

    @property
    def current_value(self):
        """
        Valor actual de la posición.
        En paper trading usamos avg_price como proxy —
        en producción consultaríamos el precio live.
        """
        return self.units * self.avg_price

    def to_dict(self):
        return {
            "id":            self.id,
            "portfolio_id":  self.portfolio_id,
            "symbol":        self.symbol,
            "units":         round(self.units, 6),
            "avg_price":     round(self.avg_price, 4),
            "current_value": round(self.current_value, 2),
            "opened_at":     str(self.opened_at),
        }


class EquityHistory(db.Model, CRUDMixin):
    __tablename__ = "equity_history"

    id           = db.Column(db.Integer, primary_key=True)
    portfolio_id = db.Column(db.Integer, db.ForeignKey("portfolios.id"), nullable=False)
    date         = db.Column(db.Date,    nullable=False)
    equity       = db.Column(db.Float,   nullable=False)
    cash         = db.Column(db.Float)
    pnl_pct      = db.Column(db.Float)   # % respecto al capital inicial

    portfolio    = db.relationship("Portfolio", back_populates="equity_history")

    __table_args__ = (
        db.UniqueConstraint("portfolio_id", "date", name="uq_equity_portfolio_date"),
    )

    def to_dict(self):
        return {
            "date":    str(self.date),
            "equity":  round(self.equity, 2),
            "cash":    round(self.cash, 2) if self.cash else None,
            "pnl_pct": round(self.pnl_pct, 4) if self.pnl_pct else None,
        }