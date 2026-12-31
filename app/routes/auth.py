from flask import Blueprint, g, jsonify, request

from ..extensions import limiter
from ..middleware import admin_required, login_required
from ..services import auth_service

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/")
def hello():
    return jsonify(
        {
            "message": "Recipe Box API (secured)",
            "recipes": "/recipes",
            "register": "POST /register",
            "login": "POST /login",
        }
    )


@auth_bp.post("/register")
@limiter.limit("3 per hour")
def register():
    user = auth_service.register(request.get_json(silent=True) or {})
    return jsonify(user), 201


@auth_bp.post("/login")
@limiter.limit("5 per minute")
def login():
    return jsonify(auth_service.login(request.get_json(silent=True) or {}))


@auth_bp.get("/me")
@login_required
def me():
    return jsonify(g.current_user)


@auth_bp.get("/users")
@admin_required
def list_users():
    return jsonify(auth_service.list_users())
