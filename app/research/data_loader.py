import time
import ccxt
import pandas as pd
from pathlib import Path
from config_.settings import SYMBOLS, TIMEFRAME, RESEARCH_EXCHANGE

exchange = getattr(ccxt, RESEARCH_EXCHANGE)()  # binance para investigación

CACHE_DIR = Path("data/cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def get_data_from_db(symbol: str, since_date: str = "2018-01-01") -> pd.Series | None:
    from flask import has_app_context
    if not has_app_context():
        return None
    from app.models.asset import Asset
    from app.models.price import Price

    asset = Asset.query.filter_by(symbol=symbol.strip().upper()).first()
    if not asset:
        return None

    rows = (
        Price.query.filter(Price.asset_id == asset.id, Price.date >= since_date)
        .order_by(Price.date.asc())
        .all()
    )
    if not rows:
        return None

    series = pd.Series({pd.Timestamp(r.date): float(r.close) for r in rows}, name="close")
    return series


def _paginate(symbol: str, since_ms: int) -> list:
    all_bars = []
    while True:
        bars = exchange.fetch_ohlcv(
            symbol,
            timeframe=TIMEFRAME,
            since=since_ms,
            limit=1000
        )
        if not bars:
            break

        all_bars.extend(bars)

        if len(bars) < 1000:
            break

        since_ms = bars[-1][0] + 86_400_000
        time.sleep(0.2)

    return all_bars


def _to_series(bars: list) -> pd.Series:
    df = pd.DataFrame(bars, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    return df["close"]


def load_universe(since_date: str = "2018-01-01",
                  min_history_days: int = 365) -> pd.DataFrame:
    print(f"Cargando universo desde {since_date}...")
    data = {}

    for symbol in SYMBOLS:
        try:
            series = get_data_from_db(symbol, since_date=since_date)
            if len(series) >= min_history_days:
                data[symbol] = series
            else:
                print(f"  {symbol}: solo {len(series)} días — excluido")
        except Exception as e:
            print(f"  {symbol}: error ({e}) — excluido")

    if not data:
        raise RuntimeError("No se pudo cargar ningún símbolo. Revisa conexión a Binance.")

    price_df = pd.DataFrame(data)
    price_df = price_df.ffill(limit=3)
    price_df = price_df.dropna(thresh=3)

    print(f"\nUniverso final: {len(price_df.columns)} activos, {len(price_df)} días")
    print(f"Desde: {price_df.index[0].date()} hasta: {price_df.index[-1].date()}")
    return price_df