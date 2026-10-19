# config/settings.py
# ─────────────────────────────────────────────────────────
# Constantes compartidas entre research/ y la app Flask.
# research/ importa: from config.settings import ...
# Flask importa su config desde config.Config (config.py)
# Este archivo sirve de puente — mismo path, sin cambiar
# ningún import existente en research/.
# ─────────────────────────────────────────────────────────

SYMBOLS = [
    "BTC/USDT",
    "ETH/USDT",
    "SOL/USDT",
    "AVAX/USDT",
    "LINK/USDT",
    "XRP/USDT",
    "DOT/USDT",
]

TIMEFRAME            = "1d"
RESEARCH_EXCHANGE    = "binance"
PRODUCTION_EXCHANGE  = "okx"

MONTHLY_CONTRIBUTION = 100.0
FEES                 = 0.001
INITIAL_CASH         = 1000.0