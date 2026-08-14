# app/controllers/views_controller.py
# Sirve el dashboard HTML — un solo blueprint para las vistas
from flask import Blueprint, send_from_directory
import os

views_bp = Blueprint("views", __name__)

@views_bp.route("/")
def index():
    return send_from_directory(
        os.path.join(os.path.dirname(__file__), "../views/templates"),
        "index.html"
    )