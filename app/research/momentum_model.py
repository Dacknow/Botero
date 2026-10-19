import pandas as pd

# momentum_model.py — score normalizado
def compute_momentum_weights(price_df):

    ret_90 = price_df.pct_change(90)
    ret_30 = price_df.pct_change(30)
    vol_30 = price_df.pct_change().rolling(30).std()

    # ✅ Z-score cada componente antes de combinar
    z_90 = (ret_90 - ret_90.mean()) / (ret_90.std() + 1e-8)
    z_30 = (ret_30 - ret_30.mean()) / (ret_30.std() + 1e-8)
    score = 0.6 * z_90 + 0.4 * z_30

    ranks    = score.rank(axis=1, ascending=False)
    selected = ranks <= 3

    inv_vol  = 1 / (vol_30 + 1e-8)
    weights  = inv_vol.div(inv_vol.sum(axis=1), axis=0)
    weights  = weights * selected
    weights  = weights.div(weights.sum(axis=1), axis=0)

    return weights.fillna(0)

