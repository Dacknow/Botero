import time
import ccxt
import pandas as pd
from pathlib import Path
from config_.settings import SYMBOLS, TIMEFRAME, RESEARCH_EXCHANGE

exchange = getattr(ccxt, RESEARCH_EXCHANGE)()  # binance para investigación

CACHE_DIR = Path("data/cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def get_data(symbol: str, since_date: str = "2018-01-01") -> pd.Series:
    cache_file = CACHE_DIR / f"{symbol.replace('/', '_')}_{TIMEFRAME}.csv"

    if cache_file.exists():
        cached = pd.read_csv(cache_file, index_col=0, parse_dates=True)["close"]
        last_cached = cached.index[-1]
        since_ms = int(last_cached.timestamp() * 1000) + 86_400_000  # +1 día
        new_bars = _paginate(symbol, since_ms)

        if new_bars:
            new_series = _to_series(new_bars)
            full = pd.concat([cached, new_series])
            full = full[~full.index.duplicated(keep="last")]
            full.to_frame("close").to_csv(cache_file)
            print(f"  {symbol}: {len(cached)} cached + {len(new_series)} nuevas = {len(full)} días")
            return full

        print(f"  {symbol}: {len(cached)} días (caché al día)")
        return cached

    # Primera descarga completa
    since_ms = int(pd.Timestamp(since_date).timestamp() * 1000)
    bars = _paginate(symbol, since_ms)

    if not bars:
        raise ValueError(f"Sin datos para {symbol}")

    series = _to_series(bars)
    series.to_frame("close").to_csv(cache_file)
    print(f"  {symbol}: {len(series)} días descargados desde {since_date}")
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
            series = get_data(symbol, since_date=since_date)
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