from research.data_loader import load_universe
from research.momentum_model import compute_momentum_weights
from research.portafolio_builder import build_portfolio
from research.metrics import print_core_metrics
import vectorbt as vbt
import pandas as pd
from config_.settings import FEES

def run_backtest():

    price_df = load_universe()
    weights = compute_momentum_weights(price_df)

    pf = build_portfolio(price_df, weights)

    print_core_metrics(pf, "Momentum Only")

    return pf
