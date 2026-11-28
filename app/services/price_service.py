# app/services/price_service.py
# ─────────────────────────────────────────────────────────
# PriceService — descarga y persiste precios de mercado.
# HERENCIA: hereda BaseService.
# SOLID — Single Responsibility: solo maneja precios.
# ─────────────────────────────────────────────────────────
import math
import time
from datetime import datetime
from decimal import Decimal
import ccxt
from sqlalchemy import func
from sqlalchemy.orm import joinedload
from app.services.base_service import BaseService
from app.models.asset import Asset
from app.models.price import Price
from app import db


class PriceService(BaseService):

    service_name = "price_service"

    def __init__(self):
        super().__init__()
        self.exchange = ccxt.binance()

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "fetch":
            if not isinstance(kwargs.get("symbol"), str) or not kwargs["symbol"].strip():
                raise ValueError("Se requiere 'symbol'")
            since_date = kwargs.get("since_date", "2024-01-01")
            try:
                datetime.strptime(since_date, "%Y-%m-%d")
            except (TypeError, ValueError) as error:
                raise ValueError("since_date debe tener formato YYYY-MM-DD") from error
            asset_type = kwargs.get("asset_type")
            if asset_type is not None and asset_type not in {"stock", "etf", "crypto"}:
                raise ValueError("asset_type debe ser 'stock', 'etf' o 'crypto'")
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
        symbol     = kwargs["symbol"].strip().upper()
        since_date = kwargs.get("since_date", "2024-01-01")
        requested_type = kwargs.get("asset_type")
        asset = Asset.query.filter_by(symbol=symbol).first()
        if asset and asset.asset_type not in {"crypto", "stock", "etf"}:
            raise ValueError(
                f"No hay proveedor de precios configurado para {asset.asset_type}"
            )
        if asset and requested_type and asset.asset_type != requested_type:
            raise ValueError(
                f"{symbol} ya está registrado como {asset.asset_type}"
            )
        if asset and asset.asset_type in {"stock", "etf"}:
            return self._fetch_yahoo_and_save(asset, since_date)
        if requested_type in {"stock", "etf"}:
            asset = asset or Asset.get_or_create(
                symbol,
                asset_type=requested_type,
                currency="USD",
                exchange="yahoo",
            )
            return self._fetch_yahoo_and_save(asset, since_date)

        since_ms   = int(datetime.strptime(since_date, "%Y-%m-%d").timestamp() * 1000)

        asset = asset or Asset.get_or_create(
            symbol,
            asset_type="crypto",
            exchange="binance",
        )

        # Precargar en memoria las fechas ya existentes en 1 sola consulta
        existing_dates = {
            row[0]
            for row in db.session.query(Price.date).filter_by(asset_id=asset.id).all()
        }

        saved = 0
        skipped = 0

        while True:
            bars = self.exchange.fetch_ohlcv(
                symbol, timeframe="1d", since=since_ms, limit=1000
            )
            if not bars:
                break

            new_rows = []
            for bar in bars:
                ts, o, h, l, c, v = bar
                bar_date = datetime.utcfromtimestamp(ts / 1000).date()

                if bar_date not in existing_dates:
                    new_rows.append(
                        Price(
                            asset_id=asset.id,
                            date=bar_date,
                            open=Decimal(str(o)) if o is not None else None,
                            high=Decimal(str(h)) if h is not None else None,
                            low=Decimal(str(l)) if l is not None else None,
                            close=Decimal(str(c)),
                            volume=Decimal(str(v)) if v is not None else None,
                            source="binance",
                        )
                    )
                    existing_dates.add(bar_date)
                    saved += 1
                else:
                    skipped += 1

            if new_rows:
                db.session.bulk_save_objects(new_rows)

            if len(bars) < 1000:
                break
            since_ms = bars[-1][0] + 86_400_000
            time.sleep(0.2)

        db.session.commit()
        self.emit_event("prices_saved", {
            "symbol": symbol, "saved": saved, "skipped": skipped
        })
        return {"symbol": symbol, "saved": saved, "skipped": skipped}

    def _fetch_yahoo_and_save(self, asset: Asset, since_date: str):
        try:
            import yfinance as yf
        except ImportError as error:
            raise RuntimeError(
                "La descarga de acciones y ETF requiere la dependencia yfinance"
            ) from error

        history = yf.Ticker(asset.symbol).history(
            start=since_date,
            interval="1d",
            auto_adjust=True,
            actions=False,
        )
        if history.empty:
            raise ValueError(
                f"Yahoo Finance no devolvió precios para {asset.symbol} desde {since_date}"
            )
        if hasattr(history.columns, "levels"):
            history.columns = history.columns.get_level_values(0)

        existing_dates = {
            row[0]
            for row in db.session.query(Price.date).filter_by(asset_id=asset.id).all()
        }
        saved = 0
        skipped = 0
        new_rows = []
        for index, row in history.iterrows():
            bar_date = index.date()
            close = row.get("Close")
            try:
                close_value = float(close)
            except (TypeError, ValueError):
                close_value = math.nan
            if not math.isfinite(close_value) or close_value <= 0:
                skipped += 1
                continue
            if bar_date in existing_dates:
                skipped += 1
                continue

            def to_decimal(column: str, places: int = 6):
                value = row.get(column)
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    return None
                if not math.isfinite(number):
                    return None
                return Decimal(str(round(number, places)))

            new_rows.append(
                Price(
                    asset_id=asset.id,
                    date=bar_date,
                    open=to_decimal("Open"),
                    high=to_decimal("High"),
                    low=to_decimal("Low"),
                    close=Decimal(str(round(close_value, 6))),
                    volume=to_decimal("Volume", 4),
                    source="yahoo",
                )
            )
            existing_dates.add(bar_date)
            saved += 1

        if new_rows:
            db.session.bulk_save_objects(new_rows)
        db.session.commit()
        self.emit_event("prices_saved", {
            "symbol": asset.symbol, "saved": saved, "skipped": skipped
        })
        return {
            "symbol": asset.symbol,
            "saved": saved,
            "skipped": skipped,
            "source": "yahoo",
        }

    def _get_history(self, **kwargs):
        symbol = kwargs["symbol"].strip().upper()
        limit  = int(kwargs.get("limit", 365))
        asset  = Asset.query.filter_by(symbol=symbol).first()
        if not asset and "-" in symbol:
            symbol = symbol.replace("-", "/")
            asset = Asset.query.filter_by(symbol=symbol).first()
        if not asset:
            return []

        prices = (
            Price.query.options(joinedload(Price.asset))
            .filter_by(asset_id=asset.id)
            .order_by(Price.date.desc())
            .limit(limit)
            .all()
        )
        return [p.to_dict() for p in reversed(prices)]

    def _get_latest(self, **kwargs):
        subq = (
            db.session.query(
                Price.asset_id,
                func.max(Price.date).label("max_date"),
            )
            .group_by(Price.asset_id)
            .subquery()
        )
        prices = (
            Price.query.options(joinedload(Price.asset))
            .join(
                subq,
                (Price.asset_id == subq.c.asset_id) & (Price.date == subq.c.max_date),
            )
            .all()
        )
        return [p.to_dict() for p in prices]

    def _get_symbols(self, **kwargs):
        rows = (
            db.session.query(Asset.symbol)
            .join(Price, Price.asset_id == Asset.id)
            .distinct()
            .order_by(Asset.symbol.asc())
            .all()
        )
        return [r[0] for r in rows]

    def _fetch_deep_history(self, **kwargs):
        """
        Descarga histórico profundo (>10 años, desde 2014-01-01) usando Yahoo Finance
        como base histórica y completa los días recientes con Binance.
        """
        import yfinance as yf

        symbol = kwargs["symbol"].strip().upper()
        since_date = kwargs.get("since_date", "2014-01-01")
        yf_symbol = symbol.replace("/USDT", "-USD").replace("/", "-")

        asset = Asset.get_or_create(symbol, asset_type="crypto", exchange="binance")
        existing_dates = {
            row[0]
            for row in db.session.query(Price.date).filter_by(asset_id=asset.id).all()
        }

        ticker = yf.Ticker(yf_symbol)
        hist = ticker.history(start=since_date, interval="1d", auto_adjust=True)

        saved = 0
        new_rows = []
        for idx, row in hist.iterrows():
            bar_date = idx.date()
            if bar_date not in existing_dates and row["Close"] > 0:
                new_rows.append(
                    Price(
                        asset_id=asset.id,
                        date=bar_date,
                        open=Decimal(str(round(float(row["Open"]), 6))),
                        high=Decimal(str(round(float(row["High"]), 6))),
                        low=Decimal(str(round(float(row["Low"]), 6))),
                        close=Decimal(str(round(float(row["Close"]), 6))),
                        volume=Decimal(str(round(float(row["Volume"]), 4))),
                        source="yfinance",
                    )
                )
                existing_dates.add(bar_date)
                saved += 1

        if new_rows:
            db.session.bulk_save_objects(new_rows)
            db.session.commit()

        # Completar los últimos días con Binance para máxima precisión reciente
        binance_res = self._fetch_and_save(symbol=symbol, since_date="2020-01-01")
        return {
            "symbol": symbol,
            "yfinance_saved": saved,
            "binance_saved": binance_res["saved"],
            "total_records": len(existing_dates) + binance_res["saved"],
        }