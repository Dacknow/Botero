import vectorbt as vbt
import pandas as pd
import numpy as np
import ccxt

# ---------------------------
# CONFIG
# ---------------------------

SYMBOLS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
    "BNB/USDT",
    "AVAX/USDT",
    "LINK/USDT"
]

TIMEFRAME = "1d"
LIMIT = 1000
MONTHLY_CONTRIBUTION = 100

exchange = ccxt.binance()

# ---------------------------
# DATA LOADER
# ---------------------------

def get_data(symbol):
    ohlcv = exchange.fetch_ohlcv(symbol, TIMEFRAME, limit=LIMIT)
    df = pd.DataFrame(ohlcv, columns=["timestamp","open","high","low","close","volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    return df["close"]

price_data = {}
for symbol in SYMBOLS:
    price_data[symbol] = get_data(symbol)

price_df = pd.DataFrame(price_data).dropna()

# ---------------------------
# MOMENTUM SCORE
# ---------------------------

ret_90 = price_df.pct_change(90)
ret_30 = price_df.pct_change(30)
vol_30 = price_df.pct_change().rolling(30).std()

score = (ret_90 + ret_30) / vol_30

# ---------------------------
# TOP 3 SELECTION
# ---------------------------

ranks = score.rank(axis=1, ascending=False)
selected = ranks <= 3

# ---------------------------
# VOLATILITY SCALING
# ---------------------------

inv_vol = 1 / vol_30
weights = inv_vol.div(inv_vol.sum(axis=1), axis=0)

weights = weights * selected

# Normalizar después de filtrar
weights = weights.div(weights.sum(axis=1), axis=0)

# ---------------------------
# MACRO FILTER (BTC MA200)
# ---------------------------

btc_ma200 = price_df["BTC/USDT"].rolling(200).mean()
macro_filter = price_df["BTC/USDT"] > btc_ma200

exposure = np.where(macro_filter, 1.0, 0.3)
weights = weights.mul(exposure, axis=0)

# ---------------------------
# CASH FLOW (DCA)
# ---------------------------

cash_flow = pd.Series(0, index=price_df.index)
cash_flow.iloc[::30] = MONTHLY_CONTRIBUTION

# ---------------------------
# PORTFOLIO
# ---------------------------

pf = vbt.Portfolio.from_weights(
    close=price_df,
    weights=weights,
    init_cash=0,
    cash_flow=cash_flow,
    fees=0.001,
    freq="1D"
)

print(pf.stats())
pf.plot().show()

# ---------------------------
# BENCHMARK BTC
# ---------------------------

btc_price = price_df["BTC/USDT"]

btc_pf = vbt.Portfolio.from_holding(
    btc_price,
    init_cash=0,
    cash_flow=cash_flow,
    fees=0.001,
    freq="1D"
)

print("===== STRATEGY =====")
print(pf.stats())

print("\n===== BTC HOLD =====")
print(btc_pf.stats())

#WALK-FORWARD ANALYSIS
split = int(len(price_df) * 0.7)

train_prices = price_df.iloc[:split]
test_prices = price_df.iloc[split:]

#SENSIBILIDAD DE PARÁMETROS
windows = [60, 90, 120]

results = {}

for w in windows:
    ret = price_df.pct_change(w)
    score = (ret + ret_30) / vol_30
    
    ranks = score.rank(axis=1, ascending=False)
    selected = ranks <= 3
    
    pf_temp = vbt.Portfolio.from_signals(
        price_df,
        entries=selected,
        exits=~selected,
        init_cash=1000,
        fees=0.001,
        freq="1D"
    )
    
    results[w] = pf_temp.sharpe_ratio()
    
print(results)

#MONTE CARLO(ROBUSTEZ)
returns = pf.returns()

simulations = []

for i in range(500):
    shuffled = returns.sample(frac=1, replace=False).values
    equity = (1 + shuffled).cumprod()
    simulations.append(equity[-1])

print("Monte Carlo Mean:", np.mean(simulations))
print("Monte Carlo Std:", np.std(simulations))

#MÉTRICAS EXTRAS
pf.max_drawdown()
pf.calmar_ratio()
pf.omega_ratio()
pf.ulcer_index()
