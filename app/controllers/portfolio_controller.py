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
    """Descarga precios históricos del proveedor asociado al activo."""
    data = request.get_json(silent=True) or {}
    symbols = data.get("symbols", ["BTC/USDT"])
    if (
        not isinstance(symbols, list)
        or not symbols
        or not all(isinstance(symbol, str) and symbol.strip() for symbol in symbols)
    ):
        return jsonify({"error": "symbols debe ser una lista no vacía"}), 400
    since_date = data.get("since_date", "2024-01-01")
    asset_type = data.get("asset_type")
    results = []
    try:
        for symbol in symbols:
            price_service.validate(
                action="fetch",
                symbol=symbol,
                since_date=since_date,
                asset_type=asset_type,
            )
        for symbol in symbols:
            results.append(price_service.run(
                action     = "fetch",
                symbol     = symbol,
                asset_type = asset_type,
                since_date = since_date,
            ))
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify(results), 200


@portfolio_bp.route("/prices/<symbol>", methods=["GET"])
@require_permission("portfolio.read")
def get_prices(symbol):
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

@portfolio_bp.route("/assets", methods=["GET"])
@require_permission("portfolio.read")
def list_assets():
    return jsonify(portfolio_service.run(
        action="list_assets",
        asset_type=request.args.get("type"),
    )), 200


@portfolio_bp.route("/assets", methods=["POST"])
@require_permission("portfolio.write")
def create_asset():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(portfolio_service.run(
            action="create_asset",
            symbol=data.get("symbol"),
            name=data.get("name"),
            asset_type=data.get("asset_type"),
        )), 201
    except ValueError as error:
        return jsonify({"error": str(error)}), 400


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
            action="get",
            portfolio_id=portfolio_id,
            user_id=int(get_jwt_identity()),
        )), 200
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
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
            user_id      = int(get_jwt_identity()),
            symbol       = data["symbol"],
            asset_type   = data.get("asset_type", "crypto"),
            units        = float(data["units"]),
            price        = float(data["price"]),
        )), 201
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@portfolio_bp.route("/<int:portfolio_id>/equity", methods=["POST"])
@require_permission("portfolio.write")
def record_equity(portfolio_id):
    try:
        return jsonify(portfolio_service.run(
            action="record_equity",
            portfolio_id=portfolio_id,
            user_id=int(get_jwt_identity()),
        )), 200
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@portfolio_bp.route("/<int:portfolio_id>/history", methods=["GET"])
@require_permission("portfolio.read")
def equity_history(portfolio_id):
    try:
        return jsonify(portfolio_service.run(
            action="equity_history",
            portfolio_id=portfolio_id,
            user_id=int(get_jwt_identity()),
        )), 200
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@portfolio_bp.route("/<int:portfolio_id>/execute", methods=["POST"])
@require_permission("portfolio.write")
def execute_model(portfolio_id):
    data = request.get_json(silent=True) or {}
    try:
        result = portfolio_service.run(
            action="execute_model",
            portfolio_id=portfolio_id,
            user_id=int(get_jwt_identity()),
            symbols=data.get("symbols"),
        )
        return jsonify(result), 200
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@portfolio_bp.route("/<int:portfolio_id>/orders", methods=["GET"])
@require_permission("portfolio.read")
def list_orders(portfolio_id):
    try:
        orders = portfolio_service.run(
            action="list_orders",
            portfolio_id=portfolio_id,
            user_id=int(get_jwt_identity()),
            limit=max(1, min(int(request.args.get("limit", 50)), 200)),
        )
        return jsonify(orders), 200
    except LookupError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        return jsonify({"error": str(e)}), 400