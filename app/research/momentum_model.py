import pandas as pd


def compute_momentum_weights(price_df: pd.DataFrame, top_n: int = 3) -> pd.DataFrame:
    # fill_method=None evita generar retornos 0.0 falsos antes de que nazca un activo
    ret_90 = price_df.pct_change(90, fill_method=None)
    ret_30 = price_df.pct_change(30, fill_method=None)
    vol_30 = price_df.pct_change(fill_method=None).rolling(30).std()

    # Z-score transversal (axis=1): compara los activos entre sí en cada fecha t
    # sin usar información futura ni mezclar escalas entre activos.
    mean_90 = ret_90.mean(axis=1)
    std_90  = ret_90.std(axis=1).fillna(0) + 1e-8
    z_90    = ret_90.sub(mean_90, axis=0).div(std_90, axis=0)

    mean_30 = ret_30.mean(axis=1)
    std_30  = ret_30.std(axis=1).fillna(0) + 1e-8
    z_30    = ret_30.sub(mean_30, axis=0).div(std_30, axis=0)

    score = 0.6 * z_90 + 0.4 * z_30

    # rank(axis=1) ignora NaN automáticamente (activos aún no listados en esa fecha)
    ranks    = score.rank(axis=1, ascending=False)
    selected = ranks <= top_n

    inv_vol  = 1.0 / (vol_30 + 1e-8)
    # Aplicar máscara de seleccionados ANTES de normalizar pesos
    raw_weights = inv_vol.where(selected, 0.0)
    row_sums    = raw_weights.sum(axis=1)

    weights = raw_weights.div(row_sums.replace(0, pd.NA), axis=0)
    return weights.fillna(0.0)

