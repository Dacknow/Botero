# app/controllers/portfolio_controller.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity
from app.controllers.decorators import require_permission, require_role
from app.services.portfolio_service import PortfolioService
from app.services.price_service import PriceService

portfolio_bp       = Blueprint("portfolio", __name__)
portfolio_service  = PortfolioService()
price_service      = PriceService()


# ── Precios ──────────────────────────────────────────────

@portfolio_bp.route("/prices/fetch", methods=["POST"])
@require_permission("portfolio.write")
def fetch_prices():
    """Descarga precios históricos de Binance y los persiste."""
    data = request.get_json()
    results = []
    for symbol in data.get("symbols", ["BTC/USDT"]):
        r = price_service.run(
            action     = "fetch",
            symbol     = symbol,
            since_date = data.get("since_date", "2024-01-01"),
        )
        results.append(r)
    return jsonify(results), 200


@portfolio_bp.route("/prices/<symbol>", methods=["GET"])
@require_permission("portfolio.read")
def get_prices(symbol):
    symbol = symbol.replace("-", "/")
    prices = price_service.run(
        action="history", symbol=symbol,
        limit=int(request.args.get("limit", 90))
    )
    return jsonify(prices), 200


@portfolio_bp.route("/prices/latest", methods=["GET"])
@require_permission("portfolio.read")
def get_latest_prices():
    return jsonify(price_service.run(action="latest")), 200


# ── Portafolios ──────────────────────────────────────────

@portfolio_bp.route("/", methods=["GET"])
@require_permission("portfolio.read")
def list_portfolios():
    user_id = get_jwt_identity()
    return jsonify(portfolio_service.run(
        action="list", user_id=int(user_id)
    )), 200


@portfolio_bp.route("/", methods=["POST"])
@require_permission("portfolio.write")
def create_portfolio():
    data    = request.get_json()
    user_id = get_jwt_identity()
    try:
        pf = portfolio_service.run(
            action       = "create",
            user_id      = int(user_id),
            name         = data["name"],
            initial_cash = data.get("initial_cash", 1000),
            mode         = data.get("mode", "paper"),
        )
        return jsonify(pf), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@portfolio_bp.route("/<int:portfolio_id>", methods=["GET"])
@require_permission("portfolio.read")
def get_portfolio(portfolio_id):
    try:
        return jsonify(portfolio_service.run(
            action="get", portfolio_id=portfolio_id
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@portfolio_bp.route("/<int:portfolio_id>/positions", methods=["POST"])
@require_permission("portfolio.write")
def add_position(portfolio_id):
    data = request.get_json()
    try:
        return jsonify(portfolio_service.run(
            action       = "add_position",
            portfolio_id = portfolio_id,
            symbol       = data["symbol"],
            units        = float(data["units"]),
            price        = float(data["price"]),
        )), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@portfolio_bp.route("/<int:portfolio_id>/equity", methods=["POST"])
@require_permission("portfolio.write")
def record_equity(portfolio_id):
    try:
        return jsonify(portfolio_service.run(
            action="record_equity", portfolio_id=portfolio_id
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@portfolio_bp.route("/<int:portfolio_id>/history", methods=["GET"])
@require_permission("portfolio.read")
def equity_history(portfolio_id):
    try:
        return jsonify(portfolio_service.run(
            action="equity_history", portfolio_id=portfolio_id
        )), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 404