# app/models/price.py
# ─────────────────────────────────────────────────────────
# Modelo Price — historial de precios OHLCV por símbolo.
# Hereda CRUDMixin para get_or_create automático.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Price(db.Model, CRUDMixin):
    __tablename__ = "prices"

    id        = db.Column(db.Integer, primary_key=True)
    symbol    = db.Column(db.String(20),  nullable=False, index=True)
    date      = db.Column(db.Date,        nullable=False, index=True)
    open      = db.Column(db.Float)
    high      = db.Column(db.Float)
    low       = db.Column(db.Float)
    close     = db.Column(db.Float,       nullable=False)
    volume    = db.Column(db.Float)
    source    = db.Column(db.String(20),  default="binance")
    created_at = db.Column(db.DateTime,   default=datetime.utcnow)

    # Índice único: un precio por símbolo por día
    __table_args__ = (
        db.UniqueConstraint("symbol", "date", name="uq_price_symbol_date"),
    )

    def to_dict(self):
        return {
            "id":     self.id,
            "symbol": self.symbol,
            "date":   str(self.date),
            "open":   self.open,
            "high":   self.high,
            "low":    self.low,
            "close":  self.close,
            "volume": self.volume,
            "source": self.source,
        }