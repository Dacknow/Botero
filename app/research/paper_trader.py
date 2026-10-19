# production/paper_trader.py
"""
Paper trading de Botero sobre OKX.
Corre diariamente. Registra señales y precios reales sin ejecutar órdenes.
"""
# production/paper_trader.py
import sys
from pathlib import Path

# Asegura que la raíz del proyecto esté en el path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Ahora sí funcionan los imports
import json
import ccxt
import pandas as pd
from datetime import datetime
from pathlib import Path

from research.data_loader    import load_universe
from research.momentum_model import compute_momentum_weights
from research.regime_model   import detect_regime
from research.risk_overlay   import apply_regime_exposure, apply_volatility_targeting
from config_.settings         import SYMBOLS, FEES, MONTHLY_CONTRIBUTION, INITIAL_CASH

LOG_DIR  = Path("data/paper_trading")
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "trades.json"
PNL_FILE = LOG_DIR / "pnl.csv"

import os
from dotenv import load_dotenv

load_dotenv()

# Para precios de mercado — sin autenticación
exchange_public = ccxt.okx()

# Para órdenes reales cuando pases a live — con API key (solo si están disponibles)
OKX_API_KEY = os.getenv("OKX_API_KEY")
OKX_SECRET = os.getenv("OKX_SECRET")
OKX_PASSPHRASE = os.getenv("OKX_PASSPHRASE")

if OKX_API_KEY and OKX_SECRET and OKX_PASSPHRASE:
    exchange_auth = ccxt.okx({
        "apiKey":   OKX_API_KEY,
        "secret":   OKX_SECRET,
        "password": OKX_PASSPHRASE,
    })
else:
    exchange_auth = None
    print("WARN: OKX API credentials not found; live trading functions are disabled.")

def get_current_prices() -> dict:
    """Precios de mercado en tiempo real vía OKX."""
    prices = {}
    for symbol in SYMBOLS:
        try:
            ticker = exchange_public.fetch_ticker(symbol)
            prices[symbol] = ticker["last"]
        except Exception as e:
            print(f"  Error precio {symbol}: {e}")
    return prices


def compute_target_weights(price_df: pd.DataFrame) -> pd.Series:
    """Calcula el vector de pesos objetivo para hoy."""
    weights_df = compute_momentum_weights(price_df)

    regime   = detect_regime(price_df["BTC/USDT"])
    weights_df = apply_regime_exposure(weights_df, regime)
    weights_df = apply_volatility_targeting(weights_df, price_df)

    # Agrega esto temporalmente en paper_trader.py dentro de compute_target_weights()
    # después de calcular weights_df
    print("\n  Score de momentum (todos los activos):")
    weights_raw = compute_momentum_weights(price_df)
    print(weights_raw.iloc[-1].sort_values(ascending=False).to_string())

    # Último vector de pesos = señal de hoy
    return weights_df.iloc[-1].fillna(0.0)


def load_state() -> dict:
    """Carga el estado del portfolio paper desde disco."""
    if LOG_FILE.exists():
        with open(LOG_FILE) as f:
            return json.load(f)
    return {
        "cash":          float(INITIAL_CASH),
        "positions":     {},   # symbol -> {"units": float, "avg_price": float}
        "equity_history": [],  # [{"date": str, "equity": float}]
        "trades":        [],
        "contributions": 0.0,
        "day":           0,
    }


def save_state(state: dict):
    with open(LOG_FILE, "w") as f:
        json.dump(state, f, indent=2, default=str)


def run_daily():
    print(f"\n{'='*40}")
    print(f"Botero Paper Trading — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*40}")

    state  = load_state()
    state["day"] += 1

    # ── Contribución mensual (cada 30 días) ──────────────────────────
    if state["day"] % 30 == 0:
        state["cash"]          += MONTHLY_CONTRIBUTION
        state["contributions"] += MONTHLY_CONTRIBUTION
        print(f"  + Contribución mensual: ${MONTHLY_CONTRIBUTION}")

    # ── Precios actuales ─────────────────────────────────────────────
    prices = get_current_prices()
    if not prices:
        print("  ! Sin precios — abortando")
        return

    # ── Valor actual del portfolio ───────────────────────────────────
    positions_value = sum(
        state["positions"].get(sym, {}).get("units", 0) * prices.get(sym, 0)
        for sym in SYMBOLS
    )
    total_equity = state["cash"] + positions_value

    print(f"\n  Cash:       ${state['cash']:>10.2f}")
    print(f"  Posiciones: ${positions_value:>10.2f}")
    print(f"  Equity:     ${total_equity:>10.2f}")
    print(f"  Aportado:   ${state['contributions']:>10.2f}")
    pnl_pct = (total_equity / max(state['contributions'] + INITIAL_CASH, 1) - 1) * 100
    print(f"  P&L:        {pnl_pct:>+.2f}%")

    # ── Señal de rebalanceo (solo el día 1 y cada 30 días) ───────────
    if state["day"] == 1 or state["day"] % 30 == 0:
        print(f"\n  Calculando señal de rebalanceo...")

        price_df      = load_universe()
        target_weights = compute_target_weights(price_df)

        print(f"\n  Pesos objetivo:")
        for sym, w in target_weights.items():
            if w > 0.01:
                print(f"    {sym:<12} {w:.1%}")

        # Calcular trades necesarios
        target_positions = {}
        for sym, w in target_weights.items():
            if w > 0.01:
                target_value = total_equity * w
                target_units = target_value / prices.get(sym, 1)
                target_positions[sym] = target_units

        # Registrar trades paper
        trades_today = []
        for sym in SYMBOLS:
            current_units = state["positions"].get(sym, {}).get("units", 0.0)
            target_units  = target_positions.get(sym, 0.0)
            delta_units   = target_units - current_units
            price         = prices.get(sym, 0)

            if abs(delta_units * price) < 1.0:  # ignorar trades < $1
                continue

            action     = "BUY" if delta_units > 0 else "SELL"
            trade_value = abs(delta_units * price)
            fee         = trade_value * FEES

            trade = {
                "date":        datetime.now().strftime("%Y-%m-%d"),
                "symbol":      sym,
                "action":      action,
                "units":       round(delta_units, 6),
                "price":       price,
                "value":       round(trade_value, 2),
                "fee":         round(fee, 4),
                "paper":       True,
            }
            trades_today.append(trade)

            # Actualizar estado paper
            prev_units = state["positions"].get(sym, {}).get("units", 0.0)
            new_units  = prev_units + delta_units
            state["positions"][sym] = {
                "units":     round(new_units, 6),
                "avg_price": price,
            }
            state["cash"] -= (delta_units * price) + fee

            print(f"    [PAPER] {action} {abs(delta_units):.4f} {sym} @ ${price:,.2f} = ${trade_value:.2f}")

        state["trades"].extend(trades_today)

    # ── Registrar equity diaria ───────────────────────────────────────
    state["equity_history"].append({
        "date":   datetime.now().strftime("%Y-%m-%d"),
        "equity": round(total_equity, 2),
        "day":    state["day"],
    })

    # ── Guardar CSV de P&L para visualización ────────────────────────
    eq_df = pd.DataFrame(state["equity_history"])
    eq_df.to_csv(PNL_FILE, index=False)

    save_state(state)
    print(f"\n  Estado guardado -> {LOG_FILE}")


if __name__ == "__main__":
    run_daily()