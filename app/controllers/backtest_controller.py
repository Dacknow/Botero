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
    """
    Ejecuta los 4 escenarios de Botero y retorna
    tabla comparativa de métricas.
    """
    data    = request.get_json() or {}
    user_id = int(get_jwt_identity())
    try:
        results = backtest_service.run(
            action   = "compare",
            symbols  = data.get("symbols", [
                "BTC/USDT", "ETH/USDT",
                "SOL/USDT", "AVAX/USDT", "LINK/USDT"
            ]),
            user_id  = user_id,
        )
        return jsonify(results), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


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
        s = backtest_service.run(
            action      = "create_strategy",
            name        = data["name"],
            description = data.get("description", ""),
            config      = data.get("config", {}),
            user_id     = user_id,
        )
        return jsonify(s), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@backtest_bp.route("/results", methods=["GET"])
@require_permission("backtest.run")
def list_results():
    results = backtest_service.run(
        action = "list_results",
        limit  = int(request.args.get("limit", 20)),
    )
    return jsonify(results), 200


@backtest_bp.route("/run", methods=["POST"])
@require_permission("backtest.run")
def run_backtest():
    data    = request.get_json()
    user_id = int(get_jwt_identity())
    try:
        result = backtest_service.run(
            action         = "run",
            strategy_name  = data["strategy_name"],
            user_id        = user_id,
        )
        return jsonify(result), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400