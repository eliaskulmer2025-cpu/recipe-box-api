import sqlite3
from datetime import datetime, timedelta, timezone

import jwt
from flask import Blueprint, current_app, jsonify, request

from ..auth import COMMON_PASSWORDS, hash_password, login_rate_allowed, verify_password
from ..db import get_db
from ..errors import error

auth_bp = Blueprint("auth", __name__)


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("a JSON object is required", 400)
    if set(data) - {"username", "email", "password"}:
        return error("unsupported registration fields", 400)
    username, email, password = (
        data.get("username"), data.get("email"), data.get("password")
    )
    if not isinstance(username, str) or not 1 <= len(username.strip()) <= 80:
        return error("username is required (1–80 characters)", 400)
    if not isinstance(email, str) or not 3 <= len(email.strip()) <= 254 or "@" not in email.strip():
        return error("valid email is required", 400)
    if not isinstance(password, str) or not 15 <= len(password) <= 128:
        return error("password must contain 15–128 characters", 400)
    if password.casefold() in COMMON_PASSWORDS or password.isspace():
        return error("choose a less common password", 400)
    if password.casefold() in {username.strip().casefold(), email.strip().casefold()}:
        return error("password must differ from account details", 400)
    db = get_db()
    try:
        with db:
            cur = db.execute(
                "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'user')",
                (username.strip(), email.strip(), hash_password(password)),
            )
            row = db.execute(
                "SELECT id, username, email, role FROM users WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
    except sqlite3.IntegrityError:
        return error("username or email already exists", 409)
    return jsonify(dict(row)), 201


@auth_bp.post("/login")
def login():
    allowed, retry_after = login_rate_allowed()
    if not allowed:
        response = error("too many login attempts; try again later", 429)
        response.headers["Retry-After"] = str(retry_after)
        return response
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("a JSON object is required", 400)
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not username.strip() or len(username) > 255:
        return error("username is required", 400)
    if not isinstance(password, str) or not password or len(password) > 1024:
        return error("password is required", 400)
    user = get_db().execute(
        "SELECT id, username, password_hash, role FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()
    # Always perform password verification, including for unknown usernames.
    valid = verify_password(user["password_hash"] if user else current_app.config["DUMMY_HASH"], password)
    if user is None or not valid:
        return error("invalid username or password", 401)
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user["id"]),
            "username": user["username"],
            "iat": now,
            "exp": now + timedelta(seconds=current_app.config["JWT_EXP_SECONDS"]),
        },
        current_app.config["JWT_SECRET"],
        algorithm="HS256",
    )
    response = jsonify({
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "token": token,
    })
    response.headers["Cache-Control"] = "no-store"
    return response, 200
