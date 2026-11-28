# portafolio_builder.py — sin dependencia de vbt para el backtest
import warnings
import pandas as pd
import numpy as np
from config_.settings import MONTHLY_CONTRIBUTION, FEES, INITIAL_CASH

ANNUAL_FACTOR = 365

class SimplePortfolio:
    """
    Portfolio matemático puro. Sin dependencias externas.
    weights.shift(1) garantiza no-lookahead: el peso de hoy
    se calculó con precios de ayer.
    """
    def __init__(self, returns_series, equity_curve=None):
        self._returns = returns_series.fillna(0.0)
        self._equity  = equity_curve  # opcional, para inspección

    def returns(self):
        return self._returns

    def annualized_return(self):
        r     = self._returns
        total = (1 + r).prod()
        years = len(r) / ANNUAL_FACTOR
        return total ** (1 / years) - 1 if years > 0 else 0.0

    def sharpe_ratio(self):
        r   = self._returns
        std = r.std()
        return (r.mean() * ANNUAL_FACTOR ** 0.5) / std if std != 0 else 0.0

    def sortino_ratio(self):
        r             = self._returns
        downside_std  = r[r < 0].std()
        return (r.mean() * ANNUAL_FACTOR ** 0.5) / downside_std if downside_std != 0 else float("inf")

    def max_drawdown(self):
        wealth = (1 + self._returns).cumprod()
        peak   = wealth.cummax()
        return ((wealth - peak) / peak).min()

    def calmar_ratio(self):
        mdd = abs(self.max_drawdown())
        return self.annualized_return() / mdd if mdd != 0 else float("inf")


def build_portfolio(price_df: pd.DataFrame,
                    weights:   pd.DataFrame) -> SimplePortfolio:
    """
    Construye un portfolio con contribuciones mensuales y fees.
    
    - weights debe estar ya ajustado por regime y vol targeting
      ANTES de llamar esta función.
    - weights.shift(1) dentro aquí evita lookahead bias.
    """
    # Alinear dimensiones
    weights = (weights
               .reindex(price_df.index)
               .reindex(columns=price_df.columns)
               .fillna(0.0))

    asset_returns = price_df.pct_change(fill_method=None).fillna(0.0)

    # shift(1): usamos pesos calculados con precios de AYER
    w = weights.shift(1).fillna(0.0)

    # Retorno bruto del portfolio cada día
    gross_returns = (w * asset_returns).sum(axis=1)

    # Fees: coste proporcional al turnover diario
    turnover      = w.diff().abs().sum(axis=1).fillna(0.0)
    fee_drag      = turnover * FEES
    port_returns  = gross_returns - fee_drag

    # Equity curve con contribuciones mensuales
    equity = INITIAL_CASH
    equity_curve = []
    for i, (r, idx) in enumerate(zip(port_returns, port_returns.index)):
        equity *= (1 + r)
        if i % 30 == 0 and i > 0:
            equity += MONTHLY_CONTRIBUTION
        equity_curve.append(equity)

    equity_series = pd.Series(equity_curve, index=port_returns.index)

    # Retornos reales de la equity curve (incluye contribuciones)
    # Para métricas puras de estrategia usamos port_returns sin contribuciones
    return SimplePortfolio(port_returns, equity_curve=equity_series)