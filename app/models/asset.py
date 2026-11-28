# app/models/asset.py
from datetime import datetime
from app import db
from app.models.base import CRUDMixin


class Asset(db.Model, CRUDMixin):
    __tablename__ = "assets"

    id         = db.Column(db.Integer, primary_key=True)
    symbol     = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name       = db.Column(db.String(120))
    asset_type = db.Column(
        db.Enum("stock", "etf", "crypto", "forex", "commodity", "index", name="asset_type_enum"),
        nullable=False,
        default="crypto",
    )
    currency   = db.Column(db.String(3), nullable=False, default="USD")
    exchange   = db.Column(db.String(30), default="binance")
    active     = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    prices    = db.relationship("Price", back_populates="asset", lazy="dynamic")
    positions = db.relationship("Position", back_populates="asset")
    orders    = db.relationship("PortfolioOrder", back_populates="asset")

    @classmethod
    def get_or_create(cls, symbol: str, **defaults) -> "Asset":
        clean_symbol = symbol.strip().upper()
        asset = cls.query.filter_by(symbol=clean_symbol).first()
        if not asset:
            if "/" in clean_symbol and "currency" not in defaults:
                defaults["currency"] = clean_symbol.split("/")[-1][:3]
            asset = cls(symbol=clean_symbol, **defaults)
            db.session.add(asset)
            db.session.flush()  # Obtiene asset.id sin cerrar la transacción
        return asset

    def to_dict(self):
        return {
            "id": self.id,
            "symbol": self.symbol,
            "name": self.name,
            "asset_type": self.asset_type,
            "currency": self.currency,
            "exchange": self.exchange,
            "active": self.active,
        }