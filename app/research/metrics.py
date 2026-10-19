# metrics.py
def calculate_core_metrics(pf):
    r = pf.returns()
    return {
        "CAGR":         float(pf.annualized_return()),
        "Total Return": float((1 + r).prod() - 1),  # retorno real del periodo
        "Sharpe":       float(pf.sharpe_ratio()),
        "Sortino":      float(pf.sortino_ratio()),
        "Max Drawdown": float(pf.max_drawdown()),
        "Calmar":       float(pf.calmar_ratio()),
        "N Days":       len(r),
    }

def print_core_metrics(pf, name="Strategy"):
    m = calculate_core_metrics(pf)
    print(f"\n{'='*30}\n📊 {name}\n{'='*30}")
    for k, v in m.items():
        print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")