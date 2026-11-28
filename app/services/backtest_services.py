# app/services/backtest_service.py
# ─────────────────────────────────────────────────────────
# BacktestService — ejecuta los 3 modelos de Botero,
# compara métricas y persiste resultados en MariaDB.
#
# HERENCIA: BacktestService → BaseService
# POLIMORFISMO: cada estrategia implementa _run_strategy()
# con su propia lógica pero el flujo de comparación
# es siempre el mismo — Template Method pattern.
#
# SOLID — Single Responsibility: solo ejecuta backtests,
# no sabe nada de HTTP ni de la BD directamente.
# ─────────────────────────────────────────────────────────

import json
import os
from decimal import Decimal
from pathlib import Path

from flask import current_app
from app import db
from app.models.backtets_result import BacktestResult
from app.models.strategy import Strategy
from app.services.base_service import BaseService
from app.research.market_calendar import resolve_market_params


class BacktestService(BaseService):

    service_name = "backtest_service"

    def validate(self, **kwargs) -> bool:
        action = kwargs.get("action")
        if action == "run" and not kwargs.get("strategy_name"):
            raise ValueError("strategy_name es requerido")
        return True

    def execute(self, **kwargs):
        action = kwargs.get("action")
        dispatch = {
            "compare":         self._compare_all,
            "walk_forward":    self._walk_forward,
            "montecarlo":      self._montecarlo,
            "paper_trader":    self._paper_trader_status,
            "list_strategies": self._list_strategies,
            "create_strategy": self._create_strategy,
            "list_results":    self._list_results,
        }
        handler = dispatch.get(action)
        if not handler:
            raise ValueError(f"Acción desconocida: {action}")
        return handler(**kwargs)

    # ── Estrategias ──────────────────────────────────────

    def _create_strategy(self, **kwargs):
        s = Strategy(
            name        = kwargs["name"],
            description = kwargs.get("description", ""),
            created_by  = kwargs.get("user_id"),
        )
        s.set_config(kwargs.get("config", {}))
        db.session.add(s)
        db.session.commit()
        self.emit_event("strategy_created", {"name": s.name})
        return s.to_dict()

    def _list_strategies(self, **kwargs):
        return [s.to_dict() for s in Strategy.query.all()]

    def _list_results(self, **kwargs):
        from sqlalchemy import func

        latest_ids = (
            db.session.query(func.max(BacktestResult.id).label("id"))
            .group_by(BacktestResult.strategy_id)
            .subquery()
        )
        results = (
            BacktestResult.query.join(latest_ids, BacktestResult.id == latest_ids.c.id)
            .join(Strategy, BacktestResult.strategy_id == Strategy.id)
            .order_by(BacktestResult.run_at.desc())
            .limit(kwargs.get("limit", 20))
            .all()
        )
        return [
            {**result.to_dict(), "strategy_name": result.strategy.name}
            for result in results
        ]

    # ── Motor cuantitativo — usa research/ directamente ──

    # def _load_prices(self, symbols: list):
    #     """
    #     Carga precios desde MariaDB en una sola consulta usando Asset.
    #     """
    #     import pandas as pd

    #     clean_symbols = [s.strip().upper() for s in symbols if str(s).strip()]
    #     assets = Asset.query.filter(Asset.symbol.in_(clean_symbols)).all()
    #     if not assets:
    #         raise ValueError(
    #             "Sin precios en BD. Ejecuta /portfolio/prices/fetch primero."
    #         )

    #     asset_map = {a.id: a.symbol for a in assets}
    #     rows = (
    #         db.session.query(Price.asset_id, Price.date, Price.close)
    #         .filter(Price.asset_id.in_(asset_map.keys()))
    #         .order_by(Price.date.asc())
    #         .all()
    #     )

    #     grouped: dict[str, dict] = {sym: {} for sym in asset_map.values()}
    #     for asset_id, price_date, close in rows:
    #         grouped[asset_map[asset_id]][price_date] = float(close)

    #     data = {
    #         sym: pd.Series(series_dict)
    #         for sym, series_dict in grouped.items()
    #         if len(series_dict) >= 200
    #     }

    #     if not data:
    #         raise ValueError(
    #             "Sin precios suficientes (>=200 días) en BD. Ejecuta /portfolio/prices/fetch primero."
    #         )

    #     df = pd.DataFrame(data)
    #     df.index = pd.to_datetime(df.index)
    #     return df.ffill(limit=3).dropna(thresh=max(1, len(df.columns) // 2))

    def _load_prices(self, symbols: list, min_days: int = 200):
        """
        Carga TODOS los registros históricos disponibles en MariaDB
        sin límite de fecha, usando consulta ligera (sin instanciar ORM)
        y preservando el historial largo aunque algunos activos sean más recientes.
        """
        import pandas as pd
        from sqlalchemy import select
        from app.models.asset import Asset
        from app.models.price import Price

        clean_symbols = [s.strip().upper() for s in symbols if str(s).strip()]

        stmt = (
            select(Asset.symbol, Price.date, Price.close)
            .join(Price, Price.asset_id == Asset.id)
            .where(Asset.symbol.in_(clean_symbols))
            .order_by(Price.date.asc())
        )
        rows = db.session.execute(stmt).all()

        if not rows:
            raise ValueError(
                "Sin precios en BD. Ejecuta /portfolio/prices/fetch primero."
            )

        # Construcción directa en DataFrame mediante pivot (mucho más rápido que bucles de Series)
        raw_df = pd.DataFrame(rows, columns=["symbol", "date", "close"])
        raw_df["close"] = raw_df["close"].astype(float)

        df = raw_df.pivot(index="date", columns="symbol", values="close")
        df.index = pd.to_datetime(df.index)
        df = df.sort_index()

        # Filtrar solo activos que cumplan el mínimo histórico individual
        valid_cols = [col for col in df.columns if df[col].count() >= min_days]
        if not valid_cols:
            raise ValueError(
                f"Ningún activo alcanza el mínimo de {min_days} registros diarios en BD."
            )

        df = df[valid_cols]

        # Rellenar solo huecos cortos (fines de semana/mantenimientos <= 3 días)
        # SIN borrar filas antiguas donde activos nuevos aún no existían (NaN antes de su IPO/listado)
        df = df.ffill(limit=3)
        return df

    def _compare_all(self, **kwargs):
        from app.research.momentum_model    import compute_momentum_weights
        from app.research.regime_model      import detect_regime
        from app.research.risk_overlay      import apply_regime_exposure, apply_volatility_targeting
        from app.research.portafolio_builder import build_portfolio
        from app.research.metrics           import calculate_core_metrics

        symbols  = kwargs.get("symbols", [
            "BTC/USDT", "ETH/USDT", "SOL/USDT",
            "AVAX/USDT", "LINK/USDT"
        ])
        user_id  = kwargs.get("user_id")
        price_df = self._load_prices(symbols)

        weights = compute_momentum_weights(price_df)
        benchmark_symbol, trading_days = self._resolve_market_params(
            list(price_df.columns)
        )
        regime = detect_regime(price_df[benchmark_symbol], trading_days)

        scenarios = [
            {
                "name":    "Momentum + Regime + Vol",
                "weights": apply_volatility_targeting(
                               apply_regime_exposure(weights.copy(), regime),
                               price_df
                           ),
            },
            {
                "name":    "Momentum + Regime",
                "weights": apply_regime_exposure(weights.copy(), regime),
            },
            {
                "name":    "Momentum puro",
                "weights": weights.copy(),
            },
        ]

        results = []
        for s in scenarios:
            pf      = build_portfolio(price_df, s["weights"])
            metrics = calculate_core_metrics(pf, trading_days=trading_days)
            metrics["name"] = s["name"]
            results.append(metrics)
            self._persist_result(s["name"], metrics, user_id)

        import pandas as pd
        benchmark_weights = pd.DataFrame(
            1.0, index=price_df.index, columns=[benchmark_symbol]
        )
        benchmark_pf = build_portfolio(
            price_df[[benchmark_symbol]], benchmark_weights
        )
        benchmark_metrics = calculate_core_metrics(
            benchmark_pf, trading_days=trading_days
        )
        benchmark_metrics["name"] = (
            "BTC Hold"
            if benchmark_symbol == "BTC/USDT"
            else f"{benchmark_symbol} Hold"
        )
        results.append(benchmark_metrics)
        self._persist_result(benchmark_metrics["name"], benchmark_metrics, user_id)

        self.emit_event("backtest_completed", {
            "scenarios": len(results),
            "best": max(results, key=lambda r: r.get("Sharpe", 0))["name"],
        })
        return results

    def _walk_forward(self, **kwargs):
        from app.research.walk_forward import walk_forward_validation

        symbols = kwargs.get("symbols", [
            "BTC/USDT", "ETH/USDT", "SOL/USDT",
            "AVAX/USDT", "LINK/USDT"
        ])
        price_df = self._load_prices(symbols)

        scenarios = [
            ("Regime + Vol",  {"use_regime": True,  "use_vol_target": True}),
            ("Sin regime",    {"use_regime": False, "use_vol_target": True}),
            ("Sin vol",       {"use_regime": True,  "use_vol_target": False}),
            ("Momentum puro", {"use_regime": False, "use_vol_target": False}),
        ]

        all_results = []
        for label, wf_kwargs in scenarios:
            _, summary = walk_forward_validation(price_df, **wf_kwargs)
            if summary:
                summary["scenario"] = label
                all_results.append(summary)

        return all_results

    def _montecarlo(self, **kwargs):
        import numpy as np
        from app.research.momentum_model    import compute_momentum_weights
        from app.research.regime_model      import detect_regime
        from app.research.risk_overlay      import apply_regime_exposure, apply_volatility_targeting
        from app.research.portafolio_builder import build_portfolio
        from config_.settings import MONTHLY_CONTRIBUTION, INITIAL_CASH

        symbols  = kwargs.get("symbols", ["BTC/USDT", "ETH/USDT", "SOL/USDT",
                                           "AVAX/USDT", "LINK/USDT"])
        sims     = int(kwargs.get("simulations", 1000))
        block    = int(kwargs.get("block_size", 20))
        if not 1 <= sims <= 10000:
            raise ValueError("simulations debe estar entre 1 y 10000")
        if block < 1:
            raise ValueError("block_size debe ser mayor que cero")
        price_df = self._load_prices(symbols)

        weights = compute_momentum_weights(price_df)
        benchmark_symbol, trading_days = self._resolve_market_params(
            list(price_df.columns)
        )
        regime = detect_regime(price_df[benchmark_symbol], trading_days)
        w_final = apply_volatility_targeting(
                      apply_regime_exposure(weights.copy(), regime),
                      price_df
                  )
        pf      = build_portfolio(price_df, w_final)
        returns = pf.returns().fillna(0).values
        n       = len(returns)
        if n == 0:
            raise ValueError("No hay retornos suficientes para la simulación")

        block = min(block, n)
        total_contributed = INITIAL_CASH + MONTHLY_CONTRIBUTION * (n // 30)
        final_equities    = []
        rng = np.random.default_rng()

        for _ in range(sims):
            n_blocks     = (n + block - 1) // block
            starts       = rng.integers(0, n - block + 1, n_blocks)
            bootstrapped = np.concatenate(
                [returns[s:s + block] for s in starts]
            )[:n]

            equity = float(INITIAL_CASH)
            for i, r in enumerate(bootstrapped):
                equity *= (1 + r)
                if i % 30 == 0 and i > 0:
                    equity += MONTHLY_CONTRIBUTION
            final_equities.append(equity)

        fe = np.array(final_equities)
        return {
            "mean":                     float(fe.mean()),
            "std":                      float(fe.std()),
            "min":                      float(fe.min()),
            "max":                      float(fe.max()),
            "p5":                       float(np.percentile(fe, 5)),
            "p95":                      float(np.percentile(fe, 95)),
            "expected_multiple":        float(fe.mean() / total_contributed),
            "prob_below_contributions": float(np.mean(fe < total_contributed)),
            "simulations":              sims,
            "n_days":                   n,
            "final_equities":           fe.tolist(),
        }

    def _paper_trader_status(self, **kwargs):
        if kwargs.get("action") != "paper_trader":
            raise ValueError("Acción inválida para consultar el paper trader")

        configured_path = (
            current_app.config.get("PAPER_TRADER_STATE_PATH")
            or os.environ.get("PAPER_TRADER_STATE_PATH")
        )
        state_path = Path(configured_path).expanduser() if configured_path else (
            Path(current_app.root_path).parent
            / "data"
            / "paper_trading"
            / "trades.json"
        )
        if not state_path.is_absolute():
            state_path = Path(current_app.root_path).parent / state_path
        if not state_path.is_file():
            raise FileNotFoundError(
                "No se encontró el estado del paper trader. "
                "Configura PAPER_TRADER_STATE_PATH en el servidor."
            )

        with state_path.open(encoding="utf-8") as state_file:
            state = json.load(state_file)

        history = state.get("equity_history")
        if not isinstance(history, list):
            raise ValueError("El estado del paper trader no contiene equity_history")

        return {
            "equity_history": history[-1000:],
            "cash": state.get("cash"),
            "contributions": state.get("contributions"),
            "day": state.get("day"),
            "updated_at": (
                history[-1].get("date")
                if history and isinstance(history[-1], dict)
                else None
            ),
        }

    @staticmethod
    def _to_decimal(val, places: int = 4):
        if val is None:
            return None
        return Decimal(str(round(float(val), places)))

    def _persist_result(self, strategy_name: str, metrics: dict, user_id=None):
        strategy = Strategy.query.filter_by(name=strategy_name).first()
        if not strategy:
            strategy = Strategy(name=strategy_name)
            strategy.set_config({})
            db.session.add(strategy)
            db.session.flush()

        result = BacktestResult(
            strategy_id  = strategy.id,
            cagr         = self._to_decimal(metrics.get("CAGR"), 4),
            sharpe       = self._to_decimal(metrics.get("Sharpe"), 4),
            sortino      = self._to_decimal(metrics.get("Sortino"), 4),
            max_dd       = self._to_decimal(metrics.get("Max Drawdown"), 4),
            calmar       = self._to_decimal(metrics.get("Calmar"), 4),
            total_return = self._to_decimal(metrics.get("Total Return"), 4),
            n_days       = metrics.get("N Days"),
            run_by       = user_id,
        )
        db.session.add(result)
        db.session.commit()

    @staticmethod
    def _resolve_market_params(symbols: list[str]) -> tuple[str, int]:
        return resolve_market_params(symbols)