import pandas as pd
import numpy as np

def detect_regime(price_series: pd.Series) -> pd.Series:
    ma50  = price_series.rolling(50).mean()
    ma200 = price_series.rolling(200).mean()
    ma200_slope = ma200.diff(20)

    # Volatilidad reciente vs volatilidad de largo plazo
    vol_30 = price_series.pct_change().rolling(30).std() * np.sqrt(365)
    vol_90 = price_series.pct_change().rolling(90).std() * np.sqrt(365)

    # Alta volatilidad = vol reciente 20% mayor que vol de largo plazo
    high_vol = vol_30 > vol_90 * 1.2

    regime = pd.Series("sideways", index=price_series.index)

    bull_quiet    = (price_series > ma200) & (ma200_slope > 0) & ~high_vol
    bull_volatile = (price_series > ma200) & (ma200_slope > 0) & high_vol
    bear          = (price_series < ma50)  & (ma200_slope < 0)

    regime[bull_quiet]    = "bull"
    regime[bull_volatile] = "bull_volatile"
    regime[bear]          = "bear"

    return regime