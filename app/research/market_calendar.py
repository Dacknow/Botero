def resolve_market_params(symbols: list[str]) -> tuple[str, int]:
    """Choose a benchmark and annual trading-day count for one market family."""
    if not symbols:
        raise ValueError("Se requiere al menos un símbolo para el backtest")

    crypto_markets = ["/" in symbol for symbol in symbols]
    if any(crypto_markets) and not all(crypto_markets):
        raise ValueError(
            "No mezcles cripto con acciones o ETF en un mismo backtest; "
            "ejecuta cada universo por separado"
        )

    benchmark = next(
        (symbol for symbol in ("BTC/USDT", "SPY") if symbol in symbols),
        symbols[0],
    )
    return benchmark, 365 if all(crypto_markets) else 252
