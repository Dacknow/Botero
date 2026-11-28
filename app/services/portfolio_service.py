# app/services/portfolio_service.py
# ─────────────────────────────────────────────────────────
# PortfolioService — CRUD de portafolios y posiciones.
# HERENCIA: BaseService → PortfolioService
# ─────────────────────────────────────────────────────────
from datetime import date
from decimal import Decimal
import math
from sqlalchemy.orm import joinedload
from app.services.base_service import BaseService
from app.models.asset import Asset
from app.models.portfolio import Portfolio, Position, PortfolioOrder, EquityHistory
from app.models.strategy import Strategy
from app import db


class PortfolioService(BaseService):

    service_name = "portfolio_service"
    model_name = "Momentum + Regime + Vol"
    default_symbols = (
        "BTC/USDT", "ETH/USDT", "SOL/USDT", "AVAX/USDT", "LINK/USDT"
    )

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "create" and not kwargs.get("name"):
            raise ValueError("name es requerido")
        if action == "create":
            initial_cash = float(kwargs.get("initial_cash", 1000))
            if not math.isfinite(initial_cash) or initial_cash <= 0:
                raise ValueError("initial_cash debe ser un número mayor que cero")
            if kwargs.get("mode", "paper") not in {"paper", "live"}:
                raise ValueError("mode debe ser 'paper' o 'live'")
        if action == "add_position":
            try:
                units = float(kwargs["units"])
                price = float(kwargs["price"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError("units y price deben ser números válidos") from error
            if not math.isfinite(units) or units <= 0:
                raise ValueError("units debe ser un número mayor que cero")
            if not math.isfinite(price) or price <= 0:
                raise ValueError("price debe ser un número mayor que cero")
            if not kwargs.get("symbol"):
                raise ValueError("symbol es requerido")
            if kwargs.get("asset_type", "crypto") not in {
                "stock", "etf", "crypto"
            }:
                raise ValueError("asset_type debe ser 'stock', 'etf' o 'crypto'")
        if action == "create_asset":
            if not isinstance(kwargs.get("symbol"), str) or not kwargs["symbol"].strip():
                raise ValueError("symbol es requerido")
            if kwargs.get("asset_type") not in {"stock", "etf", "crypto"}:
                raise ValueError("asset_type debe ser 'stock', 'etf' o 'crypto'")
        if action == "execute_model" and not kwargs.get("portfolio_id"):
            raise ValueError("portfolio_id es requerido")
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action")
        dispatch = {
            "create":          self._create,
            "get":             self._get,
            "list":            self._list,
            "list_assets":     self._list_assets,
            "create_asset":    self._create_asset,
            "delete":          self._delete,
            "add_position":    self._add_position,
            "update_position": self._update_position,
            "remove_position": self._remove_position,
            "record_equity":   self._record_equity,
            "equity_history":  self._equity_history,
            "execute_model":   self._execute_model,
            "list_orders":     self._list_orders,
        }
        handler = dispatch.get(action)
        if not handler:
            raise ValueError(f"Acción desconocida: {action}")
        return handler(**kwargs)

    def _list_assets(self, **kwargs):
        query = Asset.query.filter_by(active=True)
        asset_type = kwargs.get("asset_type")
        if asset_type:
            query = query.filter_by(asset_type=asset_type)
        return [
            asset.to_dict()
            for asset in query.order_by(Asset.symbol.asc()).all()
        ]

    def _create_asset(self, **kwargs):
        symbol = kwargs["symbol"].strip().upper()
        asset_type = kwargs["asset_type"]
        asset = Asset.query.filter_by(symbol=symbol).first()
        if asset:
            if asset.asset_type != asset_type:
                raise ValueError(
                    f"{symbol} ya está registrado como {asset.asset_type}"
                )
            return asset.to_dict()

        exchange = "binance" if asset_type == "crypto" else "yahoo"
        currency = "USD"
        asset = Asset(
            symbol=symbol,
            name=(kwargs.get("name") or "").strip() or None,
            asset_type=asset_type,
            currency=currency,
            exchange=exchange,
        )
        db.session.add(asset)
        db.session.commit()
        return asset.to_dict()

    def _create(self, **kwargs):
        initial = Decimal(str(kwargs.get("initial_cash", "1000")))
        pf = Portfolio.create(
            user_id      = kwargs["user_id"],
            name         = kwargs["name"],
            initial_cash = initial,
            cash         = initial,
            mode         = kwargs.get("mode", "paper"),
        )
        self.emit_event("portfolio_created", {
            "portfolio_id": pf.id, "name": pf.name
        })
        return pf.to_dict()

    def _get(self, **kwargs):
        pf = self._portfolio_for_request(**kwargs)
        prices = pf.latest_prices_map()
        result = pf.to_dict()
        result["positions"] = [
            p.to_dict(prefetched_price=prices.get(p.asset_id))
            for p in pf.positions
        ]
        return result

    def _list(self, **kwargs):
        user_id = kwargs.get("user_id")
        query = Portfolio.query.options(
            joinedload(Portfolio.positions).joinedload(Position.asset)
        )
        if user_id:
            query = query.filter_by(user_id=user_id)
        return [pf.to_dict() for pf in query.all()]

    def _delete(self, **kwargs):
        Portfolio.delete(kwargs["portfolio_id"])
        self.emit_event("portfolio_deleted", {"portfolio_id": kwargs["portfolio_id"]})
        return {"deleted": True}

    def _add_position(self, **kwargs):
        pf = self._portfolio_for_request(**kwargs)
        symbol = kwargs["symbol"].strip().upper()
        asset_type = kwargs.get("asset_type", "crypto")
        existing_asset = Asset.query.filter_by(symbol=symbol).first()
        if existing_asset and existing_asset.asset_type != asset_type:
            raise ValueError(
                f"{symbol} ya está registrado como {existing_asset.asset_type}"
            )
        asset = Asset.get_or_create(
            symbol,
            asset_type=asset_type,
            currency="USD",
            exchange="yahoo" if asset_type in {"stock", "etf"} else "binance",
        )

        units = Decimal(str(kwargs["units"]))
        price = Decimal(str(kwargs["price"]))
        cost = units * price
        cash_dec = Decimal(str(pf.cash))

        if cost > cash_dec + Decimal("0.00000001"):
            raise ValueError("Fondos insuficientes para abrir esta posición")

        existing = next(
            (p for p in pf.positions if p.asset_id == asset.id),
            None
        )

        if existing:
            ex_units = Decimal(str(existing.units))
            ex_avg = Decimal(str(existing.avg_price))
            total_units = ex_units + units
            existing.avg_price = (ex_units * ex_avg + units * price) / total_units
            existing.units = total_units
        else:
            pos = Position(
                portfolio_id = pf.id,
                asset_id     = asset.id,
                units        = units,
                avg_price    = price,
            )
            db.session.add(pos)

        pf.cash = cash_dec - cost
        db.session.commit()

        self.emit_event("position_opened", {
            "portfolio_id": pf.id,
            "symbol":       symbol,
            "units":        float(units),
        })
        return pf.to_dict()

    def _update_position(self, **kwargs):
        pos = Position.find_by_id(kwargs["position_id"])
        if not pos:
            raise ValueError("Posición no encontrada")
        if "units" in kwargs:
            pos.units = Decimal(str(kwargs["units"]))
        if "price" in kwargs:
            pos.avg_price = Decimal(str(kwargs["price"]))
        db.session.commit()
        self.emit_event("position_updated", {
            "position_id": pos.id,
            "portfolio_id": pos.portfolio_id,
            "symbol": pos.symbol,
        })
        return pos.to_dict()

    def _remove_position(self, **kwargs):
        pos = Position.find_by_id(kwargs["position_id"])
        if not pos:
            raise ValueError("Posición no encontrada")
        pf = pos.portfolio
        pf.cash = Decimal(str(pf.cash)) + (Decimal(str(pos.units)) * pos.current_price)
        symbol = pos.symbol
        db.session.delete(pos)
        db.session.commit()
        self.emit_event("position_closed", {
            "position_id": kwargs["position_id"],
            "portfolio_id": pf.id,
            "symbol": symbol,
        })
        return {"removed": True}

    def _record_equity(self, **kwargs):
        pf = self._portfolio_for_request(**kwargs)
        today = date.today()
        total_eq = pf.total_equity
        init_cash = Decimal(str(pf.initial_cash))
        pnl_pct = (total_eq / init_cash - Decimal("1")) if init_cash else Decimal("0")

        existing = EquityHistory.query.filter_by(
            portfolio_id=pf.id, date=today
        ).first()

        if existing:
            existing.equity  = total_eq
            existing.cash    = pf.cash
            existing.pnl_pct = pnl_pct
        else:
            db.session.add(EquityHistory(
                portfolio_id = pf.id,
                date         = today,
                equity       = total_eq,
                cash         = pf.cash,
                pnl_pct      = pnl_pct,
            ))
        db.session.commit()
        return {"equity": float(total_eq), "pnl_pct": float(pnl_pct)}

    def _equity_history(self, **kwargs):
        pf = self._portfolio_for_request(**kwargs)
        return [
            e.to_dict()
            for e in sorted(pf.equity_history, key=lambda e: e.date)
        ]

    def _portfolio_for_request(self, **kwargs):
        user_id = kwargs.get("user_id")
        if user_id is not None:
            return self._owned_portfolio(kwargs["portfolio_id"], user_id)
        pf = (
            Portfolio.query.options(
                joinedload(Portfolio.positions).joinedload(Position.asset)
            )
            .filter_by(id=kwargs["portfolio_id"])
            .first()
        )
        if not pf:
            raise LookupError("Portafolio no encontrado")
        return pf

    def _owned_portfolio(self, portfolio_id, user_id):
        pf = (
            Portfolio.query.options(
                joinedload(Portfolio.positions).joinedload(Position.asset)
            )
            .filter_by(id=portfolio_id)
            .first()
        )
        if not pf:
            raise LookupError("Portafolio no encontrado")
        if pf.user_id != user_id:
            raise PermissionError("No tienes acceso a este portafolio")
        return pf

    def _list_orders(self, **kwargs):
        pf = self._owned_portfolio(
            kwargs["portfolio_id"], kwargs["user_id"]
        )
        orders = (
            PortfolioOrder.query.options(
                joinedload(PortfolioOrder.asset),
                joinedload(PortfolioOrder.strategy_rel),
            )
            .filter_by(portfolio_id=pf.id)
            .order_by(
                PortfolioOrder.executed_at.desc(),
                PortfolioOrder.id.desc(),
            )
            .limit(int(kwargs.get("limit", 50)))
            .all()
        )
        return [order.to_dict() for order in orders]

    def _get_or_create_model_strategy(self, user_id: int) -> Strategy:
        strategy = Strategy.query.filter_by(name=self.model_name).first()
        if not strategy:
            strategy = Strategy(
                name=self.model_name,
                description="Estrategia automática Momentum + Regime + Volatility Targeting",
                config={"use_regime": True, "use_vol_target": True},
                created_by=user_id,
                active=True,
            )
            db.session.add(strategy)
            db.session.flush()
        return strategy

    def _execute_model(self, **kwargs):
        import pandas as pd
        from app.models.price import Price
        from app.research.momentum_model import compute_momentum_weights
        from app.research.regime_model import detect_regime
        from app.research.risk_overlay import (
            apply_regime_exposure,
            apply_volatility_targeting,
        )
        from config_.settings import FEES

        pf = self._owned_portfolio(
            kwargs["portfolio_id"], kwargs["user_id"]
        )
        if pf.mode != "paper":
            raise ValueError(
                "La ejecución automática solo está habilitada para portafolios paper"
            )

        requested_symbols = kwargs.get("symbols") or self.default_symbols
        if not isinstance(requested_symbols, (list, tuple)) or not requested_symbols:
            raise ValueError("symbols debe ser una lista no vacía")
        symbols = list(dict.fromkeys(
            str(symbol).strip().upper().replace("-", "/")
            for symbol in requested_symbols
            if str(symbol).strip()
        ))
        if "BTC/USDT" not in symbols:
            symbols.append("BTC/USDT")
        symbols.extend(
            position.symbol for position in pf.positions
            if position.symbol not in symbols
        )

        # Resolver todos los Asset en 1 sola consulta
        assets_by_symbol = {
            a.symbol: a
            for a in Asset.query.filter(Asset.symbol.in_(symbols)).all()
        }
        unsupported_assets = [
            asset.symbol
            for asset in assets_by_symbol.values()
            if asset.asset_type != "crypto"
        ]
        if unsupported_assets:
            raise ValueError(
                "La ejecución automática actual solo admite cripto: "
                + ", ".join(sorted(unsupported_assets))
            )

        price_data = {}
        for symbol in symbols:
            asset = assets_by_symbol.get(symbol)
            if not asset:
                raise ValueError(f"El activo {symbol} no existe en la base de datos")
            history = (
                Price.query.filter_by(asset_id=asset.id)
                .order_by(Price.date.asc())
                .all()
            )
            if len(history) < 200:
                raise ValueError(
                    f"Se requieren al menos 200 precios diarios para {symbol}; "
                    "cárgalos antes de ejecutar el modelo"
                )
            price_data[symbol] = pd.Series(
                {row.date: float(row.close) for row in history}
            )

        price_df = pd.DataFrame(price_data).sort_index()
        price_df.index = pd.to_datetime(price_df.index)
        price_df = price_df.ffill(limit=3).dropna()
        if len(price_df) < 2:
            raise ValueError("No hay suficientes precios alineados para calcular señales")
        if not all(
            math.isfinite(float(price)) and price > 0
            for price in price_df.to_numpy().flat
        ):
            raise ValueError("Los precios deben ser valores positivos y finitos")

        signal_prices = price_df.iloc[:-1]
        weights = compute_momentum_weights(signal_prices)
        regime = detect_regime(signal_prices["BTC/USDT"])
        weights = apply_regime_exposure(weights, regime)
        weights = apply_volatility_targeting(weights, signal_prices)

        signal_date = weights.index[-1]
        latest_prices = price_df.iloc[-1]
        target_weights = weights.loc[signal_date].fillna(0).clip(lower=0)
        weight_total = float(target_weights.sum())
        if weight_total > 1:
            target_weights = target_weights / weight_total

        strategy_obj = self._get_or_create_model_strategy(kwargs["user_id"])

        existing_orders = (
            PortfolioOrder.query.options(
                joinedload(PortfolioOrder.asset),
                joinedload(PortfolioOrder.strategy_rel),
            )
            .filter_by(
                portfolio_id=pf.id,
                strategy_id=strategy_obj.id,
                signal_date=signal_date.date(),
            )
            .order_by(PortfolioOrder.id.asc())
            .all()
        )
        if existing_orders:
            return {
                "portfolio": pf.to_dict(),
                "model": strategy_obj.name,
                "signal_date": str(signal_date.date()),
                "orders": [order.to_dict() for order in existing_orders],
                "target_weights": {
                    symbol: round(float(weight), 6)
                    for symbol, weight in target_weights.items()
                    if weight > 0
                },
                "already_executed": True,
            }

        cash_float = float(pf.cash)
        market_values = {
            position.symbol: float(position.units) * float(latest_prices[position.symbol])
            for position in pf.positions
        }
        equity = cash_float + sum(market_values.values())
        if not math.isfinite(equity) or equity <= 0:
            raise ValueError("El equity del portafolio debe ser mayor que cero")

        orders = []
        positions = {position.symbol: position for position in pf.positions}

        def save_order(symbol: str, side: str, units: float, price: float):
            notional = units * price
            fee = notional * FEES
            asset = assets_by_symbol[symbol]
            order = PortfolioOrder(
                portfolio_id=pf.id,
                asset_id=asset.id,
                strategy_id=strategy_obj.id,
                side=side.upper(),
                units=Decimal(str(round(units, 8))),
                price=Decimal(str(round(price, 6))),
                notional=Decimal(str(round(notional, 4))),
                fee=Decimal(str(round(fee, 4))),
                signal_date=signal_date.date(),
            )
            db.session.add(order)
            orders.append(order)
            return notional, fee

        for symbol, position in list(positions.items()):
            price = float(latest_prices[symbol])
            pos_units = float(position.units)
            target_value = equity * float(target_weights.get(symbol, 0))
            current_value = pos_units * price
            if current_value <= target_value + 0.01:
                continue
            units = min(pos_units, (current_value - target_value) / price)
            notional, fee = save_order(symbol, "SELL", units, price)
            cash_float += notional - fee
            remaining_units = pos_units - units
            if remaining_units <= 1e-10:
                db.session.delete(position)
                positions.pop(symbol)
            else:
                position.units = Decimal(str(round(remaining_units, 8)))

        for symbol in symbols:
            price = float(latest_prices[symbol])
            position = positions.get(symbol)
            current_units = float(position.units) if position else 0.0
            target_value = equity * float(target_weights.get(symbol, 0))
            additional_units = target_value / price - current_units
            if additional_units * price <= 0.01:
                continue
            affordable_units = cash_float / (price * (1 + FEES))
            units = min(additional_units, affordable_units)
            if units <= 1e-10:
                continue
            notional, fee = save_order(symbol, "BUY", units, price)
            cash_float = max(0.0, cash_float - notional - fee)
            if position:
                old_units = float(position.units)
                old_avg = float(position.avg_price)
                new_units = old_units + units
                new_avg = (old_units * old_avg + notional + fee) / new_units
                position.avg_price = Decimal(str(round(new_avg, 6)))
                position.units = Decimal(str(round(new_units, 8)))
            else:
                asset = assets_by_symbol[symbol]
                position = Position(
                    portfolio_id=pf.id,
                    asset_id=asset.id,
                    units=Decimal(str(round(units, 8))),
                    avg_price=Decimal(str(round((notional + fee) / units, 6))),
                )
                db.session.add(position)
                positions[symbol] = position

        pf.cash = Decimal(str(round(cash_float, 4)))
        db.session.commit()

        self.emit_event("model_executed", {
            "portfolio_id": pf.id,
            "model": strategy_obj.name,
            "orders": len(orders),
        })
        return {
            "portfolio": pf.to_dict(),
            "model": strategy_obj.name,
            "signal_date": str(signal_date.date()),
            "orders": [order.to_dict() for order in orders],
            "target_weights": {
                symbol: round(float(weight), 6)
                for symbol, weight in target_weights.items()
                if weight > 0
            },
            "already_executed": False,
        }

    def _resolve_market_params(symbols: list[str]) -> tuple[str, int]:
        """Retorna (benchmark_symbol, trading_days) según la composición del universo."""
        has_crypto = any("/" in s for s in symbols)
        if has_crypto:
            return "BTC/USDT", 365
        return "SPY", 252