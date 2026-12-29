from datetime import datetime, timedelta, timezone

import jwt
from flask import current_app

from ..auth import COMMON_PASSWORDS, hash_password, verify_password
from ..data.users import DuplicateUserError, find_user_for_login, insert_user


class AuthError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def register(data):
    if not isinstance(data, dict):
        raise AuthError("a JSON object is required", 400)
    if set(data) - {"username", "email", "password"}:
        raise AuthError("unsupported registration fields", 400)
    username, email, password = (
        data.get("username"), data.get("email"), data.get("password")
    )
    if not isinstance(username, str) or not 1 <= len(username.strip()) <= 80:
        raise AuthError("username is required (1–80 characters)", 400)
    if not isinstance(email, str) or not 3 <= len(email.strip()) <= 254 or "@" not in email.strip():
        raise AuthError("valid email is required", 400)
    if not isinstance(password, str) or not 15 <= len(password) <= 128:
        raise AuthError("password must contain 15–128 characters", 400)
    if password.casefold() in COMMON_PASSWORDS or password.isspace():
        raise AuthError("choose a less common password", 400)
    if password.casefold() in {username.strip().casefold(), email.strip().casefold()}:
        raise AuthError("password must differ from account details", 400)
    try:
        return insert_user(username.strip(), email.strip(), hash_password(password))
    except DuplicateUserError:
        raise AuthError("username or email already exists", 409) from None


def login(data):
    if not isinstance(data, dict):
        raise AuthError("a JSON object is required", 400)
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not username.strip() or len(username) > 255:
        raise AuthError("username is required", 400)
    if not isinstance(password, str) or not password or len(password) > 1024:
        raise AuthError("password is required", 400)
    user = find_user_for_login(username.strip())
    # Always perform password verification, including for unknown usernames.
    valid = verify_password(user["password_hash"] if user else current_app.config["DUMMY_HASH"], password)
    if user is None or not valid:
        raise AuthError("invalid username or password", 401)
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
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "token": token,
    }
