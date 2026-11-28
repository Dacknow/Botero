import pandas as pd
import numpy as np


def detect_regime(price_series: pd.Series, trading_days: int = 365) -> pd.Series:
    """
    Detecta el régimen de mercado sobre el activo benchmark (BTC/USDT o SPY).
    - trading_days=365 para cripto (24/7)
    - trading_days=252 para acciones/ETFs (NYSE/NASDAQ)
    """
    ma50  = price_series.rolling(50).mean()
    ma200 = price_series.rolling(200).mean()
    ma200_slope = ma200.diff(20)

    returns = price_series.pct_change(fill_method=None)
    vol_30  = returns.rolling(30).std() * np.sqrt(trading_days)
    vol_90  = returns.rolling(90).std() * np.sqrt(trading_days)

    high_vol = vol_30 > vol_90 * 1.2

    regime = pd.Series("sideways", index=price_series.index)

    bull_quiet    = (price_series > ma200) & (ma200_slope > 0) & ~high_vol
    bull_volatile = (price_series > ma200) & (ma200_slope > 0) & high_vol
    bear          = (price_series < ma50)  & (ma200_slope < 0)

    regime[bull_quiet]    = "bull"
    regime[bull_volatile] = "bull_volatile"
    regime[bear]          = "bear"

    return regime