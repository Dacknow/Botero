# walk_forward.py — fix del reindex con propagación correcta de pesos
import pandas as pd
import numpy as np


from app.research.momentum_model    import compute_momentum_weights
from app.research.regime_model      import detect_regime
from app.research.portafolio_builder import build_portfolio
from app.research.metrics           import calculate_core_metrics
from app.research.risk_overlay      import apply_volatility_targeting, apply_regime_exposure
from app.research.market_calendar  import resolve_market_params


def walk_forward_validation(price_df,
                             train_ratio=0.6,
                             test_ratio=0.2,
                             step_ratio=0.05,   # ← nuevo: avanza 10% cada vez
                             use_regime=True,
                             use_vol_target=True):
    benchmark_symbol, trading_days = resolve_market_params(
        list(price_df.columns)
    )
    total_len  = len(price_df)
    train_days = int(total_len * train_ratio)
    test_days  = int(total_len * test_ratio)
    step_days  = int(total_len * step_ratio)  # 100 días por paso

    results   = []
    train_end = train_days

    while train_end + test_days <= total_len:
        train_slice = price_df.iloc[:train_end]
        test_slice  = price_df.iloc[train_end:train_end + test_days]

        if len(test_slice) < 50:
            break

        # ── Pesos calculados SOLO con train ──────────────────────────────
        # Tomamos el último vector de pesos del período de train
        # y lo propagamos fijo a todos los días del test.
        # Esto simula un rebalanceo mensual real: decides al final del
        # período de train y mantienes hasta el próximo.
        train_weights = compute_momentum_weights(train_slice.tail(200))

        if train_weights.empty or train_weights.iloc[-1].isna().all():
            train_end += test_days
            continue

        last_weights = train_weights.iloc[-1]  # vector del último día de train

        weights_test = pd.DataFrame(
            np.tile(last_weights.values, (len(test_slice), 1)),
            index   = test_slice.index,
            columns = last_weights.index,
        ).reindex(columns=price_df.columns, fill_value=0.0)

        # ── Vol targeting ────────────────────────────────────────────────
        if use_vol_target:
            # Contexto: últimos 60 días de train + test completo
            # para que el rolling tenga historia al inicio del test
            vol_ctx     = pd.concat([train_slice.tail(60), test_slice])
            weights_ctx = pd.concat([
                pd.DataFrame(
                    np.tile(last_weights.values, (min(60, len(train_slice)), 1)),
                    index   = train_slice.tail(60).index,
                    columns = last_weights.index,
                ).reindex(columns=price_df.columns, fill_value=0.0),
                weights_test
            ])
            weights_scaled = apply_volatility_targeting(weights_ctx, vol_ctx)
            weights_test   = weights_scaled.reindex(test_slice.index)

        # ── Regime overlay ───────────────────────────────────────────────
        if use_regime:
            benchmark_ctx = pd.concat([
                train_slice[benchmark_symbol].tail(250),
                test_slice[benchmark_symbol],
            ])
            regime_full = detect_regime(
                benchmark_ctx, trading_days=trading_days
            )
            regime_test  = regime_full.reindex(test_slice.index).fillna("sideways")
            weights_test = apply_regime_exposure(weights_test, regime_test)

        # ── Debug rápido (quitar cuando todo funcione) ───────────────────
        w_sum = weights_test.sum(axis=1)
        if w_sum.abs().sum() == 0:
            print(f"[WF] ⚠ weights cero en ventana train_end={train_end}")
            train_end += test_days
            continue

        pf      = build_portfolio(test_slice, weights_test)
        metrics = calculate_core_metrics(pf, trading_days=trading_days)
        results.append(metrics)

        train_end += step_days

    if not results:
        print("⚠ No se generaron ventanas walk-forward.")
        return None, None

    results_df = pd.DataFrame(results)

    summary = {
        "avg_cagr":            results_df["CAGR"].mean(),
        "avg_sharpe":          results_df["Sharpe"].mean(),
        "avg_max_dd":          results_df["Max Drawdown"].mean(),
        "positive_windows_pct": (results_df["CAGR"] > 0).mean(),
        "n_windows":           len(results_df),
        "per_window":          results_df[["CAGR","Sharpe","Max Drawdown"]].round(4).to_dict("records"),
    }

    return results_df, summary