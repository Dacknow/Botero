# model_comparison.py
import vectorbt as vbt
import pandas as pd
import numpy as np
from pprint import pprint

from research.data_loader import load_universe
from research.momentum_model import compute_momentum_weights
from research.regime_model import detect_regime
from research.risk_overlay import apply_regime_exposure, apply_volatility_targeting
from research.portafolio_builder import build_portfolio
from research.metrics import print_core_metrics
from research.walk_forward import walk_forward_validation
from config_.settings import FEES, MONTHLY_CONTRIBUTION, INITIAL_CASH


def monte_carlo_with_contributions(pf, price_index, monthly_contribution, simulations=1000, block_size=20):
    returns = pf.returns().fillna(0).values
    n = len(returns)

    cash_flow = pd.Series(0.0, index=price_index)
    cash_flow.iloc[::30] = monthly_contribution
    cash_flow = cash_flow.values

    total_contributed = monthly_contribution * (n / 30)
    final_equities = []

    for _ in range(simulations):
        # Block bootstrap — preserva autocorrelación y volatility clustering
        n_blocks = n // block_size + 1
        starts = np.random.randint(0, n - block_size, n_blocks)
        bootstrapped = np.concatenate([returns[s:s + block_size] for s in starts])[:n]

        equity = INITIAL_CASH
        for r, cf in zip(bootstrapped, cash_flow):
            equity = equity * (1 + r) + cf

        final_equities.append(equity)

    final_equities = np.array(final_equities)

    return {
        "mean":                    float(final_equities.mean()),
        "std":                     float(final_equities.std()),
        "min":                     float(final_equities.min()),
        "max":                     float(final_equities.max()),
        "p5":                      float(np.percentile(final_equities, 5)),
        "p95":                     float(np.percentile(final_equities, 95)),
        "expected_multiple":       float(final_equities.mean() / total_contributed),
        "prob_below_contributions": float(np.mean(final_equities < total_contributed)),
    }


def compare_models():
    price_df = load_universe()

    # --- Momentum puro ---
    weights = compute_momentum_weights(price_df)
    pf_simple = build_portfolio(price_df, weights)

    # --- Momentum + Regime (aplicado en weights, NO en build_portfolio) ---
    regime = detect_regime(price_df["BTC/USDT"])
    weights_regime = apply_regime_exposure(weights.copy(), regime)
    pf_regime = build_portfolio(price_df, weights_regime)

    # --- BTC Hold (mismo INITIAL_CASH para comparación justa) ---
    cash_flow = pd.Series(0.0, index=price_df.index)
    cash_flow.iloc[::30] = MONTHLY_CONTRIBUTION

    try:
        btc_pf = vbt.Portfolio.from_holding(
            price_df["BTC/USDT"],
            init_cash=INITIAL_CASH,   # ← igual que momentum
            cash_flow=cash_flow,
            fees=FEES,
            freq="1D"
        )
    except Exception:
        price_btc = price_df[["BTC/USDT"]]
        weights_btc = pd.DataFrame(1.0, index=price_btc.index, columns=price_btc.columns)
        btc_pf = build_portfolio(price_btc, weights_btc)

    print_core_metrics(pf_simple, "Momentum")
    print_core_metrics(pf_regime, "Momentum + Regime")
    print_core_metrics(btc_pf, "BTC Hold")

    print("\n🎲 Monte Carlo (Regime) — block bootstrap")
    mc = monte_carlo_with_contributions(
        pf_regime, price_df.index, MONTHLY_CONTRIBUTION, simulations=1000
    )
    pprint(mc)

    # --- Walk-forward experiments ---
    for label, kwargs in [
        ("with regime + vol targeting", {}),
        ("no regime",                  {"use_regime": False}),
        ("no vol targeting",           {"use_vol_target": False}),
        ("pure momentum, no overlays", {"use_regime": False, "use_vol_target": False}),
    ]:
        print(f"\n--- Walk-forward ({label})")
        _, summary = walk_forward_validation(price_df, **kwargs)
        if summary:
            pprint(summary)

    return pf_simple, pf_regime, btc_pf