# app/controllers/backtest_controller.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import get_jwt_identity
from app.controllers.decorators import require_permission
from app.services.backtest_services import BacktestService

backtest_bp      = Blueprint("backtest", __name__)
backtest_service = BacktestService()


@backtest_bp.route("/compare", methods=["POST"])
@require_permission("backtest.run")
def compare_models():
    data    = request.get_json() or {}
    user_id = int(get_jwt_identity())
    try:
        results = backtest_service.run(
            action  = "compare",
            symbols = data.get("symbols", [
                "BTC/USDT", "ETH/USDT", "SOL/USDT",
                "AVAX/USDT", "LINK/USDT"
            ]),
            user_id = user_id,
        )
        return jsonify(results), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@backtest_bp.route("/walk-forward", methods=["POST"])
@require_permission("backtest.run")
def walk_forward():
    """
    Ejecuta walk-forward validation para los 4 escenarios.
    Retorna resultados por ventana para el dashboard.
    """
    data = request.get_json() or {}
    try:
        results = backtest_service.run(
            action  = "walk_forward",
            symbols = data.get("symbols", [
                "BTC/USDT", "ETH/USDT", "SOL/USDT",
                "AVAX/USDT", "LINK/USDT"
            ]),
        )
        return jsonify(results), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@backtest_bp.route("/montecarlo", methods=["POST"])
@require_permission("backtest.run")
def montecarlo():
    """
    Monte Carlo con block bootstrap — 1000 simulaciones por defecto.
    """
    data = request.get_json() or {}
    try:
        result = backtest_service.run(
            action      = "montecarlo",
            symbols     = data.get("symbols", [
                "BTC/USDT", "ETH/USDT", "SOL/USDT",
                "AVAX/USDT", "LINK/USDT"
            ]),
            simulations = data.get("simulations", 1000),
            block_size  = data.get("block_size", 20),
        )
        return jsonify(result), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@backtest_bp.route("/paper-trader", methods=["GET"])
@require_permission("backtest.run")
def paper_trader_status():
    """Retorna la curva de equity del paper trader configurado en el servidor."""
    try:
        result = backtest_service.run(action="paper_trader")
        return jsonify(result), 200
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404


@backtest_bp.route("/strategies", methods=["GET"])
@require_permission("backtest.run")
def list_strategies():
    return jsonify(backtest_service.run(action="list_strategies")), 200


@backtest_bp.route("/strategies", methods=["POST"])
@require_permission("backtest.run")
def create_strategy():
    data    = request.get_json()
    user_id = int(get_jwt_identity())
    try:
        return jsonify(backtest_service.run(
            action      = "create_strategy",
            name        = data["name"],
            description = data.get("description", ""),
            config      = data.get("config", {}),
            user_id     = user_id,
        )), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@backtest_bp.route("/results", methods=["GET"])
@require_permission("backtest.run")
def list_results():
    return jsonify(backtest_service.run(
        action = "list_results",
        limit  = int(request.args.get("limit", 20)),
    )), 200