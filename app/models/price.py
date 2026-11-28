# app/models/price.py
# ─────────────────────────────────────────────────────────
# Modelo Price — historial de precios OHLCV por símbolo.
# Hereda CRUDMixin para get_or_create automático.
# ─────────────────────────────────────────────────────────
from datetime import datetime
from sqlalchemy.ext.hybrid import hybrid_property
from app import db
from app.models.base import CRUDMixin


class Price(db.Model, CRUDMixin):
    __tablename__ = "prices"

    id         = db.Column(
        db.BigInteger().with_variant(db.Integer, "sqlite"),
        primary_key=True,
    )
    asset_id   = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False)
    date       = db.Column(db.Date, nullable=False, index=True)
    open       = db.Column(db.Numeric(18, 6))
    high       = db.Column(db.Numeric(18, 6))
    low        = db.Column(db.Numeric(18, 6))
    close      = db.Column(db.Numeric(18, 6), nullable=False)
    volume     = db.Column(db.Numeric(20, 4))
    source     = db.Column(db.String(20), default="binance")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    asset = db.relationship("Asset", back_populates="prices")

    __table_args__ = (
        db.UniqueConstraint("asset_id", "date", name="uq_prices_asset_date"),
    )

    @hybrid_property
    def symbol(self):
        return self.asset.symbol if self.asset else None

    def to_dict(self):
        return {
            "id":       self.id,
            "asset_id": self.asset_id,
            "symbol":   self.symbol,
            "date":     str(self.date),
            "open":     float(self.open) if self.open is not None else None,
            "high":     float(self.high) if self.high is not None else None,
            "low":      float(self.low) if self.low is not None else None,
            "close":    float(self.close),
            "volume":   float(self.volume) if self.volume is not None else None,
            "source":   self.source,
        }