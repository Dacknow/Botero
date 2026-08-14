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
import numpy as np
import pandas as pd
from datetime import datetime
from app.services.base_service import BaseService
from app.models.strategy       import Strategy
from app.models.backtets_result import BacktestResult
from app.models.price          import Price
from app import db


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
            "run":             self._run_backtest,
            "compare":         self._compare_all,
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
        """Persiste una configuración de estrategia."""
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
        results = (BacktestResult.query
                   .order_by(BacktestResult.run_at.desc())
                   .limit(kwargs.get("limit", 20))
                   .all())
        return [r.to_dict() for r in results]

    # ── Backtest core ────────────────────────────────────

    def _load_prices_from_db(self, symbols: list) -> pd.DataFrame:
        """
        Carga precios desde MariaDB en vez de Binance.
        SOLID — Dependency Inversion: el servicio depende
        de la abstracción Price, no de ccxt directamente.
        """
        data = {}
        for symbol in symbols:
            prices = (Price.query
                      .filter_by(symbol=symbol)
                      .order_by(Price.date.asc())
                      .all())
            if prices:
                data[symbol] = pd.Series(
                    {p.date: p.close for p in prices}
                )
        if not data:
            raise ValueError("No hay precios en la BD. Ejecuta /portfolio/prices/fetch primero.")

        df = pd.DataFrame(data)
        df.index = pd.to_datetime(df.index)
        return df.ffill(limit=3).dropna(thresh=max(1, len(df.columns) // 2))

    def _compute_metrics(self, returns: pd.Series, name: str) -> dict:
        """
        Calcula métricas estándar a partir de una serie de retornos.
        POLIMORFISMO: se llama igual para cualquier estrategia.
        """
        r       = returns.fillna(0)
        n_days  = len(r)
        years   = n_days / 365

        total   = float((1 + r).prod() - 1)
        cagr    = float((1 + total) ** (1 / years) - 1) if years > 0 else 0

        std     = float(r.std())
        sharpe  = float(r.mean() * 365**0.5 / std) if std > 0 else 0

        down    = r[r < 0].std()
        sortino = float(r.mean() * 365**0.5 / down) if down > 0 else float("inf")

        wealth  = (1 + r).cumprod()
        peak    = wealth.cummax()
        max_dd  = float(((wealth - peak) / peak).min())

        calmar  = cagr / abs(max_dd) if max_dd != 0 else float("inf")

        return {
            "name":         name,
            "cagr":         round(cagr,    4),
            "total_return": round(total,   4),
            "sharpe":       round(sharpe,  4),
            "sortino":      round(sortino, 4),
            "max_dd":       round(max_dd,  4),
            "calmar":       round(calmar,  4),
            "n_days":       n_days,
        }

    # ── Estrategias concretas ────────────────────────────

    def _momentum_returns(self, price_df: pd.DataFrame,
                          use_regime: bool = True,
                          use_vol: bool    = True) -> pd.Series:
        """
        Calcula retornos de la estrategia momentum.
        POLIMORFISMO: use_regime y use_vol modifican
        el comportamiento sin cambiar la firma del método.
        """
        ret_90 = price_df.pct_change(90)
        ret_30 = price_df.pct_change(30)
        vol_30 = price_df.pct_change().rolling(30).std()

        # Z-score normalizado
        z90    = (ret_90 - ret_90.mean()) / (ret_90.std() + 1e-8)
        z30    = (ret_30 - ret_30.mean()) / (ret_30.std() + 1e-8)
        score  = 0.6 * z90 + 0.4 * z30

        ranks    = score.rank(axis=1, ascending=False)
        selected = (ranks <= 3).astype(float)

        inv_vol  = 1 / (vol_30 + 1e-8)
        weights  = inv_vol.div(inv_vol.sum(axis=1), axis=0) * selected
        weights  = weights.div(weights.sum(axis=1).replace(0, 1), axis=0)

        # Regime overlay
        if use_regime and "BTC/USDT" in price_df.columns:
            btc    = price_df["BTC/USDT"]
            ma50   = btc.rolling(50).mean()
            ma200  = btc.rolling(200).mean()
            slope  = ma200.diff(20)
            vol_r  = btc.pct_change().rolling(30).std() * 365**0.5
            vol_90 = btc.pct_change().rolling(90).std() * 365**0.5
            hi_vol = vol_r > vol_90 * 1.2

            exposure = pd.Series(0.7, index=btc.index)
            exposure[( btc > ma200) & (slope > 0) & ~hi_vol] = 1.0
            exposure[( btc > ma200) & (slope > 0) &  hi_vol] = 0.8
            exposure[( btc < ma50)  & (slope < 0)]           = 0.5
            weights = weights.mul(exposure, axis=0)

        # Vol targeting
        if use_vol:
            proxy  = price_df.pct_change().mean(axis=1)
            pvol   = proxy.rolling(30).std() * 365**0.5
            scale  = (0.25 / pvol).clip(upper=2.0).fillna(1.0)
            weights = weights.mul(scale, axis=0)

        # Retornos del portfolio (shift evita lookahead)
        asset_ret = price_df.pct_change().fillna(0)
        w         = weights.shift(1).fillna(0)
        turnover  = w.diff().abs().sum(axis=1).fillna(0)
        port_ret  = (w * asset_ret).sum(axis=1) - turnover * 0.001
        return port_ret

    def _btc_hold_returns(self, price_df: pd.DataFrame) -> pd.Series:
        """BTC Buy & Hold como benchmark."""
        if "BTC/USDT" not in price_df.columns:
            raise ValueError("BTC/USDT no está en los precios")
        return price_df["BTC/USDT"].pct_change().fillna(0)

    # ── Comparación de modelos ───────────────────────────

    def _compare_all(self, **kwargs):
        """
        Ejecuta los 4 escenarios y compara métricas.
        Template Method: el flujo es fijo, las estrategias varían.
        """
        symbols  = kwargs.get("symbols", ["BTC/USDT", "ETH/USDT",
                                           "SOL/USDT", "AVAX/USDT",
                                           "LINK/USDT"])
        user_id  = kwargs.get("user_id")
        price_df = self._load_prices_from_db(symbols)

        scenarios = [
            ("Momentum + Regime + Vol", True,  True),
            ("Momentum + Regime",       True,  False),
            ("Momentum puro",           False, False),
        ]

        results = []
        for name, use_regime, use_vol in scenarios:
            ret     = self._momentum_returns(price_df, use_regime, use_vol)
            metrics = self._compute_metrics(ret, name)
            results.append(metrics)
            self._persist_result(name, metrics, user_id)

        # BTC Hold benchmark
        btc_ret  = self._btc_hold_returns(price_df)
        btc_m    = self._compute_metrics(btc_ret, "BTC Hold")
        results.append(btc_m)
        self._persist_result("BTC Hold", btc_m, user_id)

        self.emit_event("backtest_completed", {
            "scenarios": len(results),
            "best":      max(results, key=lambda r: r["sharpe"])["name"],
        })
        return results

    def _run_backtest(self, **kwargs):
        """Ejecuta el backtest de una estrategia específica por nombre."""
        strategy = Strategy.query.filter_by(
            name=kwargs["strategy_name"]
        ).first()
        if not strategy:
            raise ValueError(f"Estrategia '{kwargs['strategy_name']}' no encontrada")

        config   = strategy.get_config()
        symbols  = config.get("symbols", ["BTC/USDT", "ETH/USDT"])
        price_df = self._load_prices_from_db(symbols)

        ret     = self._momentum_returns(
            price_df,
            use_regime = config.get("use_regime", True),
            use_vol    = config.get("use_vol_target", True),
        )
        metrics = self._compute_metrics(ret, strategy.name)
        self._persist_result(strategy.name, metrics, kwargs.get("user_id"))
        return metrics

    def _persist_result(self, strategy_name: str, metrics: dict, user_id=None):
        """Persiste el resultado en backtest_results."""
        strategy = Strategy.query.filter_by(name=strategy_name).first()
        if not strategy:
            strategy = Strategy(name=strategy_name)
            strategy.set_config({})
            db.session.add(strategy)
            db.session.commit()

        result = BacktestResult(
            strategy_id  = strategy.id,
            cagr         = metrics.get("cagr"),
            sharpe       = metrics.get("sharpe"),
            sortino      = metrics.get("sortino"),
            max_dd       = metrics.get("max_dd"),
            calmar       = metrics.get("calmar"),
            total_return = metrics.get("total_return"),
            n_days       = metrics.get("n_days"),
            run_by       = user_id,
        )
        db.session.add(result)
        db.session.commit()