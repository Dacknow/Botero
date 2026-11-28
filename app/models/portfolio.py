# app/models/portfolio.py
# ─────────────────────────────────────────────────────────
# Modelos Portfolio, Position y EquityHistory.
# Relación: un Portfolio tiene muchas Positions y
# un historial de Equity diario.
# ─────────────────────────────────────────────────────────
# app/models/portfolio.py
from datetime import datetime
from decimal import Decimal
from sqlalchemy import func
from sqlalchemy.ext.hybrid import hybrid_property
from app import db
from app.models.base import CRUDMixin


class Portfolio(db.Model, CRUDMixin):
    __tablename__ = "portfolios"

    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    name         = db.Column(db.String(100), nullable=False)
    initial_cash = db.Column(db.Numeric(18, 4), nullable=False, default=Decimal("1000.0000"))
    cash         = db.Column(db.Numeric(18, 4), nullable=False, default=Decimal("1000.0000"))
    mode         = db.Column(
        db.Enum("paper", "live", "backtest", name="portfolio_mode_enum"),
        nullable=False,
        default="paper",
    )
    created_at   = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    active       = db.Column(db.Boolean, nullable=False, default=True)

    positions      = db.relationship("Position", back_populates="portfolio",
                                     cascade="all, delete-orphan")
    equity_history = db.relationship("EquityHistory", back_populates="portfolio",
                                     cascade="all, delete-orphan")
    orders         = db.relationship("PortfolioOrder", back_populates="portfolio",
                                     cascade="all, delete-orphan")

    def latest_prices_map(self) -> dict[int, Decimal]:
        """Obtiene en 1 sola consulta el último precio de todos los activos del portafolio."""
        from app.models.price import Price

        asset_ids = [p.asset_id for p in self.positions]
        if not asset_ids:
            return {}

        subq = (
            db.session.query(
                Price.asset_id,
                func.max(Price.date).label("max_date"),
            )
            .filter(Price.asset_id.in_(asset_ids))
            .group_by(Price.asset_id)
            .subquery()
        )
        rows = (
            db.session.query(Price.asset_id, Price.close)
            .join(
                subq,
                (Price.asset_id == subq.c.asset_id) & (Price.date == subq.c.max_date),
            )
            .all()
        )
        return {asset_id: Decimal(str(close)) for asset_id, close in rows}

    @property
    def positions_value(self) -> Decimal:
        prices = self.latest_prices_map()
        total = Decimal("0")
        for p in self.positions:
            price = prices.get(p.asset_id, Decimal(str(p.avg_price)))
            total += Decimal(str(p.units)) * price
        return total

    @property
    def total_equity(self) -> Decimal:
        return Decimal(str(self.cash)) + self.positions_value

    def to_dict(self):
        prices = self.latest_prices_map()
        pos_val = sum(
            Decimal(str(p.units)) * prices.get(p.asset_id, Decimal(str(p.avg_price)))
            for p in self.positions
        )
        cash_dec = Decimal(str(self.cash))
        return {
            "id":              self.id,
            "user_id":         self.user_id,
            "name":            self.name,
            "initial_cash":    float(self.initial_cash),
            "cash":            round(float(cash_dec), 2),
            "positions_value": round(float(pos_val), 2),
            "total_equity":    round(float(cash_dec + pos_val), 2),
            "mode":            self.mode,
            "created_at":      str(self.created_at),
        }


class Position(db.Model, CRUDMixin):
    __tablename__ = "positions"

    id           = db.Column(db.Integer, primary_key=True)
    portfolio_id = db.Column(db.Integer, db.ForeignKey("portfolios.id"), nullable=False)
    asset_id     = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False)
    units        = db.Column(db.Numeric(18, 8), nullable=False, default=Decimal("0"))
    avg_price    = db.Column(db.Numeric(18, 6), nullable=False, default=Decimal("0"))
    opened_at    = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at   = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    portfolio = db.relationship("Portfolio", back_populates="positions")
    asset     = db.relationship("Asset", back_populates="positions")

    __table_args__ = (
        db.UniqueConstraint("portfolio_id", "asset_id", name="uq_positions_portfolio_asset"),
    )

    @hybrid_property
    def symbol(self):
        return self.asset.symbol if self.asset else None

    @property
    def current_price(self) -> Decimal:
        from app.models.price import Price

        latest = (
            Price.query.filter_by(asset_id=self.asset_id)
            .order_by(Price.date.desc())
            .first()
        )
        return Decimal(str(latest.close)) if latest else Decimal(str(self.avg_price))

    @property
    def current_value(self) -> Decimal:
        return Decimal(str(self.units)) * self.current_price

    def to_dict(self, prefetched_price: Decimal | None = None):
        curr = prefetched_price if prefetched_price is not None else self.current_price
        units_dec = Decimal(str(self.units))
        avg_dec = Decimal(str(self.avg_price))
        return {
            "id":             self.id,
            "portfolio_id":   self.portfolio_id,
            "asset_id":       self.asset_id,
            "symbol":         self.symbol,
            "asset_type":     self.asset.asset_type if self.asset else None,
            "units":          round(float(units_dec), 6),
            "avg_price":      round(float(avg_dec), 4),
            "current_price":  round(float(curr), 4),
            "current_value":  round(float(units_dec * curr), 2),
            "unrealized_pnl": round(float(units_dec * (curr - avg_dec)), 2),
            "opened_at":      str(self.opened_at),
        }


class PortfolioOrder(db.Model, CRUDMixin):
    __tablename__ = "portfolio_orders"

    id           = db.Column(db.BigInteger, primary_key=True)
    portfolio_id = db.Column(db.Integer, db.ForeignKey("portfolios.id"), nullable=False)
    asset_id     = db.Column(db.Integer, db.ForeignKey("assets.id"), nullable=False)
    strategy_id  = db.Column(db.Integer, db.ForeignKey("strategies.id"), nullable=True)
    side         = db.Column(db.Enum("BUY", "SELL", name="order_side_enum"), nullable=False)
    units        = db.Column(db.Numeric(18, 8), nullable=False)
    price        = db.Column(db.Numeric(18, 6), nullable=False)
    notional     = db.Column(db.Numeric(18, 4), nullable=False)
    fee          = db.Column(db.Numeric(18, 4), nullable=False, default=Decimal("0"))
    signal_date  = db.Column(db.Date, nullable=False)
    executed_at  = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    portfolio    = db.relationship("Portfolio", back_populates="orders")
    asset        = db.relationship("Asset", back_populates="orders")
    strategy_rel = db.relationship("Strategy", back_populates="orders")

    @hybrid_property
    def symbol(self):
        return self.asset.symbol if self.asset else None

    @hybrid_property
    def strategy(self):
        return self.strategy_rel.name if self.strategy_rel else "manual"

    def to_dict(self):
        return {
            "id":           self.id,
            "portfolio_id": self.portfolio_id,
            "asset_id":     self.asset_id,
            "symbol":       self.symbol,
            "side":         self.side.lower(),
            "units":        round(float(self.units), 8),
            "price":        round(float(self.price), 4),
            "notional":     round(float(self.notional), 2),
            "fee":          round(float(self.fee), 4),
            "strategy_id":  self.strategy_id,
            "strategy":     self.strategy,
            "signal_date":  str(self.signal_date),
            "executed_at":  str(self.executed_at),
        }


class EquityHistory(db.Model, CRUDMixin):
    __tablename__ = "equity_history"

    id           = db.Column(db.Integer, primary_key=True)
    portfolio_id = db.Column(db.Integer, db.ForeignKey("portfolios.id"), nullable=False)
    date         = db.Column(db.Date, nullable=False)
    equity       = db.Column(db.Numeric(18, 4), nullable=False)
    cash         = db.Column(db.Numeric(18, 4))
    pnl_pct      = db.Column(db.Numeric(10, 4))

    portfolio = db.relationship("Portfolio", back_populates="equity_history")

    __table_args__ = (
        db.UniqueConstraint("portfolio_id", "date", name="uq_equity_portfolio_date"),
    )

    def to_dict(self):
        return {
            "date":    str(self.date),
            "equity":  round(float(self.equity), 2),
            "cash":    round(float(self.cash), 2) if self.cash is not None else None,
            "pnl_pct": round(float(self.pnl_pct), 4) if self.pnl_pct is not None else None,
        }