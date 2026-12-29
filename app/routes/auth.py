from flask import Blueprint, jsonify, request

from ..auth import login_rate_allowed
from ..errors import error
from ..services import auth_service

auth_bp = Blueprint("auth", __name__)


@auth_bp.errorhandler(auth_service.AuthError)
def handle_auth_error(exc):
    return error(str(exc), exc.status)


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True)
    return jsonify(auth_service.register(data)), 201


@auth_bp.post("/login")
def login():
    # Count every attempt before parsing the body, including oversized requests.
    allowed, retry_after = login_rate_allowed()
    if not allowed:
        response = error("too many login attempts; try again later", 429)
        response.headers["Retry-After"] = str(retry_after)
        return response
    data = request.get_json(silent=True)
    return jsonify(auth_service.login(data)), 200
