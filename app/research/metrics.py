import numpy as np
import pandas as pd


def calculate_core_metrics(pf, trading_days: int = 365) -> dict:
    r = pf.returns().fillna(0.0)
    n_days = len(r)
    total_return = float((1.0 + r).prod() - 1.0)

    if n_days > 0 and (1.0 + total_return) > 0:
        cagr = float((1.0 + total_return) ** (trading_days / n_days) - 1.0)
    else:
        cagr = 0.0

    std = float(r.std())
    sharpe = float((r.mean() / std) * np.sqrt(trading_days)) if std > 1e-12 else 0.0

    downside = r[r < 0]
    down_std = float(downside.std()) if len(downside) > 1 else 0.0
    sortino = float((r.mean() / down_std) * np.sqrt(trading_days)) if down_std > 1e-12 else 0.0

    max_dd = float(pf.max_drawdown())
    calmar = float(cagr / abs(max_dd)) if abs(max_dd) > 1e-12 else 0.0

    return {
        "CAGR":         cagr,
        "Total Return": total_return,
        "Sharpe":       sharpe,
        "Sortino":      sortino,
        "Max Drawdown": max_dd,
        "Calmar":       calmar,
        "N Days":       n_days,
    }


def print_core_metrics(pf, name: str = "Strategy", trading_days: int = 365):
    m = calculate_core_metrics(pf, trading_days=trading_days)
    print(f"\n{'='*30}\n📊 {name}\n{'='*30}")
    for k, v in m.items():
        print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")