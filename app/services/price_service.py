# app/services/price_service.py
# ─────────────────────────────────────────────────────────
# PriceService — descarga precios de Binance y los persiste.
# HERENCIA: hereda BaseService.
# SOLID — Single Responsibility: solo maneja precios.
# ─────────────────────────────────────────────────────────
import time
from datetime import date, datetime
import ccxt
from app.services.base_service import BaseService
from app.models.price import Price
from app import db


class PriceService(BaseService):

    service_name = "price_service"

    def __init__(self):
        super().__init__()
        # Binance para datos históricos — sin API key
        self.exchange = ccxt.binance()

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "fetch" and not kwargs.get("symbol"):
            raise ValueError("Se requiere 'symbol'")
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action")
        dispatch = {
            "fetch":   self._fetch_and_save,
            "history": self._get_history,
            "latest":  self._get_latest,
            "symbols": self._get_symbols,
        }
        handler = dispatch.get(action)
        if not handler:
            raise ValueError(f"Acción desconocida: {action}")
        return handler(**kwargs)

    def _fetch_and_save(self, **kwargs):
        """
        Descarga velas OHLCV de Binance desde since_date
        y las persiste en MariaDB. Ignora duplicados.
        """
        symbol     = kwargs["symbol"]
        since_date = kwargs.get("since_date", "2024-01-01")
        since_ms   = int(datetime.strptime(since_date, "%Y-%m-%d").timestamp() * 1000)

        saved = 0
        skipped = 0

        while True:
            bars = self.exchange.fetch_ohlcv(
                symbol, timeframe="1d", since=since_ms, limit=1000
            )
            if not bars:
                break

            for bar in bars:
                ts, o, h, l, c, v = bar
                bar_date = datetime.utcfromtimestamp(ts / 1000).date()

                # Ignorar duplicados — UniqueConstraint lo garantiza
                existing = Price.query.filter_by(
                    symbol=symbol, date=bar_date
                ).first()

                if not existing:
                    db.session.add(Price(
                        symbol=symbol, date=bar_date,
                        open=o, high=h, low=l, close=c, volume=v
                    ))
                    saved += 1
                else:
                    skipped += 1

            if len(bars) < 1000:
                break
            since_ms = bars[-1][0] + 86_400_000
            time.sleep(0.2)

        db.session.commit()
        self.emit_event("prices_saved", {
            "symbol": symbol, "saved": saved, "skipped": skipped
        })
        return {"symbol": symbol, "saved": saved, "skipped": skipped}

    def _get_history(self, **kwargs):
        """Retorna precios históricos de un símbolo."""
        symbol = kwargs["symbol"]
        limit  = int(kwargs.get("limit", 365))
        prices = (Price.query
                  .filter_by(symbol=symbol)
                  .order_by(Price.date.desc())
                  .limit(limit).all())
        return [p.to_dict() for p in reversed(prices)]

    def _get_latest(self, **kwargs):
        """Último precio de cada símbolo."""
        from sqlalchemy import func
        subq = (db.session.query(
                    Price.symbol,
                    func.max(Price.date).label("max_date"))
                .group_by(Price.symbol).subquery())
        prices = (Price.query
                  .join(subq, (Price.symbol == subq.c.symbol) &
                              (Price.date   == subq.c.max_date))
                  .all())
        return [p.to_dict() for p in prices]

    def _get_symbols(self, **kwargs):
        """Lista de símbolos disponibles en la BD."""
        from sqlalchemy import distinct
        syms = db.session.query(distinct(Price.symbol)).all()
        return [s[0] for s in syms]