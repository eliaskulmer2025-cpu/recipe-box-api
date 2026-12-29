import sqlite3
import time
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .errors import error

bp = Blueprint("auth", __name__)
# A small offline teaching example, not a comprehensive breached-password list.
COMMON_PASSWORDS = {
    "password", "password123", "password12345678", "123456789012345",
    "1234567890123456", "qwerty123456789", "admin123", "letmein",
    "passwordpassword", "iloveyouiloveyou",
}


def hash_password(plain_password):
    return generate_password_hash(
        plain_password,
        method="pbkdf2:sha256:600000"
    )


def verify_password(stored_hash, candidate_password):
    return check_password_hash(stored_hash, candidate_password)


def read_identity(required=True):
    """Verify bearer token and load current identity and role from SQLite."""
    header = request.headers.get("Authorization")
    g.current_user_id = None
    g.current_role = None
    if header is None and not required:
        return None  # Anonymous public read.
    parts = (header or "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return error("missing or invalid token", 401)
    try:
        claims = jwt.decode(
            parts[1],
            current_app.config["JWT_SECRET"],
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
        subject = claims["sub"]
        if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal():
            raise ValueError("invalid subject")
        user_id = int(subject)
        if not 0 < user_id <= 9223372036854775807:
            raise ValueError("invalid subject")
    except jwt.ExpiredSignatureError:
        return error("token expired, please log in again", 401)
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        return error("missing or invalid token", 401)
    user = get_db().execute(
        "SELECT id, role FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if user is None:
        return error("missing or invalid token", 401)
    g.current_user_id = user["id"]
    g.current_role = user["role"]
    return None


def require_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        failure = read_identity(required=True)
        if failure is not None:
            return failure
        return view(*args, **kwargs)
    return wrapped


def optional_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        failure = read_identity(required=False)
        if failure is not None:
            return failure
        return view(*args, **kwargs)
    return wrapped


def login_rate_allowed():
    """Persistent, per-IP fixed-window limit for login attempts."""
    client = request.remote_addr or "unknown"
    now = int(time.time())
    window = current_app.config["LOGIN_WINDOW"]
    start = now - now % window
    db = get_db()
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM login_attempts WHERE window_start < ?", (start,))
        row = db.execute(
            "SELECT attempts FROM login_attempts WHERE client = ?", (client,)
        ).fetchone()
        if row is not None and row["attempts"] >= current_app.config["LOGIN_LIMIT"]:
            return False, start + window - now
        db.execute("""
            INSERT INTO login_attempts (client, window_start, attempts)
            VALUES (?, ?, 1)
            ON CONFLICT(client) DO UPDATE SET attempts = attempts + 1
        """, (client, start))
    return True, 0


@bp.post("/register")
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


@bp.post("/login")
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
