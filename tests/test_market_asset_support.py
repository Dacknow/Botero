import importlib
import sys
import types
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from flask import Flask

from app import db
from app.models.asset import Asset
from app.models.price import Price
from app.models.portfolio import Portfolio, Position
from app.models.role import Role
from app.services.backtest_services import BacktestService
from app.services.portfolio_service import PortfolioService
from app.services.price_service import PriceService
from app.research.walk_forward import walk_forward_validation
from app.models.user import User


class MarketAssetSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = Flask(__name__)
        cls.app.config.update(
            SQLALCHEMY_DATABASE_URI="sqlite://",
            SQLALCHEMY_TRACK_MODIFICATIONS=False,
        )
        db.init_app(cls.app)
        with cls.app.app_context():
            for module_name in (
                "app.models.user",
                "app.models.role",
                "app.models.permission",
                "app.models.audit_log",
                "app.models.strategy",
                "app.models.backtets_result",
                "app.models.portfolio",
                "app.models.session",
            ):
                importlib.import_module(module_name)
            db.create_all()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.Model.metadata.drop_all(
                bind=db.engine,
                tables=[Price.__table__, Asset.__table__],
            )
            db.session.remove()

    def setUp(self):
        with self.app.app_context():
            db.drop_all()
            db.create_all()

    def test_yahoo_history_is_saved_and_existing_dates_are_skipped(self):
        history = pd.DataFrame(
            {
                "Open": [100.0, 101.0],
                "High": [102.0, 103.0],
                "Low": [99.0, 100.0],
                "Close": [101.0, 102.0],
                "Volume": [1000.0, 1200.0],
            },
            index=pd.to_datetime(["2024-01-02", "2024-01-03"]),
        )
        fake_ticker = types.SimpleNamespace(history=Mock(return_value=history))
        fake_yfinance = types.SimpleNamespace(Ticker=Mock(return_value=fake_ticker))
        with self.app.app_context():
            db.session.add(Asset(
                symbol="AAPL",
                asset_type="stock",
                currency="USD",
                exchange="yahoo",
            ))
            db.session.commit()
            service = PriceService()
            with patch.dict(sys.modules, {"yfinance": fake_yfinance}):
                first = service.run(
                    action="fetch",
                    symbol="AAPL",
                    since_date="2024-01-01",
                )
                second = service.run(
                    action="fetch",
                    symbol="AAPL",
                    since_date="2024-01-01",
                )

            self.assertEqual(first["saved"], 2)
            self.assertEqual(first["source"], "yahoo")
            self.assertEqual(second["saved"], 0)
            self.assertEqual(second["skipped"], 2)
            self.assertEqual(Price.query.count(), 2)

    def test_etf_can_be_registered_for_market_data(self):
        service = PortfolioService()
        with self.app.app_context():
            asset = service.run(
                action="create_asset",
                symbol="spy",
                asset_type="etf",
            )

            self.assertEqual(asset["symbol"], "SPY")
            self.assertEqual(asset["asset_type"], "etf")
            self.assertEqual(asset["exchange"], "yahoo")
            with self.assertRaises(ValueError):
                service.run(
                    action="create_asset",
                    symbol="SPY",
                    asset_type="stock",
                )

    def test_stock_position_can_be_added_to_a_users_portfolio(self):
        with self.app.app_context():
            role = Role(name="user")
            user = User(
                username="market-test",
                email="market-test@example.com",
                password="hashed",
                role=role,
            )
            db.session.add(user)
            db.session.flush()
            portfolio = Portfolio(
                user_id=user.id,
                name="Market test",
                initial_cash=1000,
                cash=1000,
                mode="paper",
            )
            db.session.add(portfolio)
            db.session.commit()

            PortfolioService().run(
                action="add_position",
                portfolio_id=portfolio.id,
                user_id=user.id,
                symbol="AAPL",
                asset_type="stock",
                units=2,
                price=100,
            )

            position = Position.query.filter_by(
                portfolio_id=portfolio.id
            ).one()
            self.assertEqual(position.asset.symbol, "AAPL")
            self.assertEqual(position.asset.asset_type, "stock")
            self.assertEqual(float(portfolio.cash), 800)

    def test_market_params_select_an_available_benchmark(self):
        self.assertEqual(
            BacktestService._resolve_market_params(["AAPL", "MSFT"]),
            ("AAPL", 252),
        )
        self.assertEqual(
            BacktestService._resolve_market_params(["AAPL", "SPY"]),
            ("SPY", 252),
        )
        self.assertEqual(
            BacktestService._resolve_market_params(["BTC/USDT", "ETH/USDT"]),
            ("BTC/USDT", 365),
        )
        with self.assertRaises(ValueError):
            BacktestService._resolve_market_params(["BTC/USDT", "AAPL"])

    def test_compare_runs_for_a_single_stock_universe(self):
        index = pd.date_range("2020-01-01", periods=400, freq="B")
        prices = pd.DataFrame(
            {"SPY": 100 + pd.Series(range(400), index=index) * 0.1},
            index=index,
        )
        service = BacktestService()
        with (
            patch.object(service, "_load_prices", return_value=prices),
            patch.object(service, "_persist_result"),
            patch.object(service, "emit_event"),
        ):
            results = service._compare_all(symbols=["SPY"])

        self.assertIn("SPY Hold", [result["name"] for result in results])
        self.assertEqual(len(results), 4)

    def test_walk_forward_runs_without_crypto_benchmark(self):
        index = pd.date_range("2020-01-01", periods=400, freq="B")
        prices = pd.DataFrame(
            {"SPY": 100 + pd.Series(range(400), index=index) * 0.1},
            index=index,
        )

        _, summary = walk_forward_validation(
            prices,
            use_regime=True,
            use_vol_target=False,
        )

        self.assertIsNotNone(summary)
        self.assertGreater(summary["n_windows"], 0)


if __name__ == "__main__":
    unittest.main()
