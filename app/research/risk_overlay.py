import pandas as pd
import numpy as np
from app.research.market_calendar import resolve_market_params


def apply_volatility_targeting(weights,
                                price_df,
                                target_vol=0.25,
                                vol_lookback=30):

    _, trading_days = resolve_market_params(list(price_df.columns))
    returns = price_df.pct_change(fill_method=None)

    # Volatilidad rolling del portafolio igual ponderado
    proxy_vol = (
        returns.mean(axis=1).rolling(vol_lookback).std()
        * np.sqrt(trading_days)
    )

    scaling = target_vol / proxy_vol
    scaling = scaling.clip(upper=2.0)  # evitar leverage extremo
    scaling = scaling.fillna(1.0)

    scaled_weights = weights.mul(scaling, axis=0)

    return scaled_weights

def apply_regime_exposure(weights, regime):

    # 1️⃣ Asegurar tipos numéricos
    weights = weights.astype(float)

    # 'sideways' is what detect_regime produces for neutral periods
    # risk_overlay.py — menos agresivo en bear, no frenamos tanto
    # risk_overlay.py — exposure_map actualizado
    exposure_map = {
        "bull":          1.0,
        "bull_volatile": 0.8,   # nuevo
        "sideways":      0.7,   # antes 0.6
        "bear":          0.5,   # antes 0.30
    }

    exposure = regime.map(exposure_map)

    # Blindaje
    exposure = pd.to_numeric(exposure, errors="coerce")
    exposure = exposure.fillna(1.0)

    # 2️⃣ Convertir exposición a float explícitamente
    exposure = exposure.astype(float)

    # 3️⃣ Alinear índices
    exposure = exposure.reindex(weights.index)

    weights = weights.apply(pd.to_numeric, errors="coerce")
    exposure = pd.to_numeric(exposure, errors="coerce")

    # 4️⃣ Multiplicar
    scaled_weights = weights.mul(exposure, axis=0)
    

    return scaled_weights