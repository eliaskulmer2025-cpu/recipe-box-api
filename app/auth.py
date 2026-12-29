import time
from functools import wraps

import jwt
from flask import current_app, g, request
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .errors import error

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
