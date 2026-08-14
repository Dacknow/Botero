# app/controllers/signals_controller.py
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from app.services.regime_service import RegimeService
from app.services.momentum_service import MomentumService

signals_bp      = Blueprint("signals", __name__)
regime_service  = RegimeService()
momentum_service = MomentumService()

@signals_bp.route("/regime", methods=["POST"])
@jwt_required()
def detect_regime():
    data = request.get_json()
    try:
        result = regime_service.run(btc_prices=data["btc_prices"])
        return jsonify(result), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

@signals_bp.route("/momentum", methods=["POST"])
@jwt_required()
def get_momentum():
    data = request.get_json()
    try:
        result = momentum_service.run(prices=data["prices"])
        return jsonify(result), 200
    except ValueError as e:
        return jsonify({"error": str(e)}), 400