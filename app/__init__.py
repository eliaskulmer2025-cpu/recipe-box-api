"""Recipe Box API — BE104: authentication, ownership and role authorization.
Install: python -m pip install Flask PyJWT python-dotenv
Back up recipes.db before replacing the old application.
See setup instructions accompanying this file.
"""

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from time import time

import click
import jwt
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .config import BASE_DIR, config_map


def create_app(config_name):
    load_dotenv(BASE_DIR.parent / ".env")
    JWT_SECRET = os.getenv("JWT_SECRET")
    if not JWT_SECRET:
        raise RuntimeError("JWT_SECRET environment variable is required.")
    if len(JWT_SECRET.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 bytes.")

    TOKEN_SECONDS = int(os.getenv("JWT_EXP_SECONDS", "3600"))
    if TOKEN_SECONDS <= 0:
        raise RuntimeError("JWT_EXP_SECONDS must be positive.")

    app = Flask(__name__, static_folder=None)
    if config_name not in config_map:
        raise ValueError(f"Unknown configuration: {config_name}")
    app.config.from_object(config_map[config_name]())

    # A small offline teaching example, not a comprehensive breached-password list.
    COMMON_PASSWORDS = {
        "password", "password123", "password12345678", "123456789012345",
        "1234567890123456", "qwerty123456789", "admin123", "letmein",
        "passwordpassword", "iloveyouiloveyou",
    }
    LOGIN_LIMIT = app.config["LOGIN_LIMIT"]
    LOGIN_WINDOW = app.config["LOGIN_WINDOW"]
    DUMMY_HASH = generate_password_hash(
        "unused-dummy-password",
        method="pbkdf2:sha256:600000"
    )

    def error(message, status):
        response = jsonify({"error": message})
        response.status_code = status
        if status == 401:
            response.headers["WWW-Authenticate"] = "Bearer"
        return response

    def hash_password(plain_password):
        return generate_password_hash(
            plain_password,
            method="pbkdf2:sha256:600000"
        )

    def verify_password(stored_hash, candidate_password):
        return check_password_hash(stored_hash, candidate_password)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(exception):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        """Create missing tables and add missing columns without deleting old rows."""
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user'
                        CHECK (role IN ('user', 'admin'))
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS recipes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    ingredients TEXT NOT NULL,
                    instructions TEXT NOT NULL DEFAULT '',
                    is_public INTEGER NOT NULL DEFAULT 1
                        CHECK (is_public IN (0, 1)),
                    owner_id INTEGER NOT NULL REFERENCES users(id)
                )
            """)
            users = {r["name"] for r in db.execute("PRAGMA table_info(users)")}
            recipes = {r["name"] for r in db.execute("PRAGMA table_info(recipes)")}
            if not {"id", "username", "email", "password_hash"} <= users:
                raise RuntimeError("Existing users schema differs; inspect it before migrating.")
            if not {"id", "title", "ingredients", "instructions", "is_public"} <= recipes:
                raise RuntimeError("Existing recipes schema differs; inspect it before migrating.")
            if "role" not in users:
                db.execute("""
                    ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'
                        CHECK (role IN ('user', 'admin'))
                """)
            if "owner_id" not in recipes:
                # Old recipes have no reliable owner. Leave them unassigned.
                db.execute("ALTER TABLE recipes ADD COLUMN owner_id INTEGER REFERENCES users(id)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_username_unique ON users(username)")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email)")
            db.execute("CREATE INDEX IF NOT EXISTS recipes_owner_idx ON recipes(owner_id)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS login_attempts (
                    client TEXT PRIMARY KEY,
                    window_start INTEGER NOT NULL,
                    attempts INTEGER NOT NULL
                )
            """)

    @app.cli.command("init-db")
    def init_db_command():
        init_db()
        click.echo("Database initialized.")

    @app.cli.command("make-admin")
    @click.argument("username")
    def make_admin(username):
        """Promote an existing account locally; no public route can set roles."""
        db = get_db()
        with db:
            cursor = db.execute(
                "UPDATE users SET role = 'admin' WHERE username = ?", (username,)
            )
            if cursor.rowcount != 1:
                raise click.ClickException("User not found.")
        click.echo("Admin role assigned.")

    @app.cli.command("assign-owner")
    @click.argument("recipe_id", type=int)
    @click.argument("username")
    def assign_owner(recipe_id, username):
        """Assign a legacy, unowned recipe to a confirmed owner."""
        db = get_db()
        with db:
            user = db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user is None:
                raise click.ClickException("User not found.")
            cursor = db.execute(
                "UPDATE recipes SET owner_id = ? WHERE id = ? AND owner_id IS NULL",
                (user["id"], recipe_id),
            )
            if cursor.rowcount != 1:
                raise click.ClickException("Recipe missing or already has an owner.")
        click.echo("Recipe owner assigned.")

    def recipe_to_dict(row):
        return {
            "id": row["id"],
            "title": row["title"],
            "ingredients": row["ingredients"],
            "instructions": row["instructions"],
            "is_public": bool(row["is_public"]),
            "owner_id": row["owner_id"],
        }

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
                JWT_SECRET,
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

    def can_manage_recipe(recipe):
        return g.current_user_id is not None and (
            g.current_role == "admin" or recipe["owner_id"] == g.current_user_id
        )

    def require_recipe_owner_or_admin(view):
        """Apply both authentication and object-level authorization before writes."""
        @require_auth
        @wraps(view)
        def wrapped(recipe_id, *args, **kwargs):
            db = get_db()
            # Keep the ownership check and mutation in the same write transaction.
            db.execute("BEGIN IMMEDIATE")
            recipe = db.execute(
                "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
            ).fetchone()
            if recipe is None:
                db.rollback()
                return error("recipe not found", 404)
            if not can_manage_recipe(recipe):
                db.rollback()
                return error("forbidden", 403)
            try:
                return view(recipe_id, *args, **kwargs)
            finally:
                if db.in_transaction:
                    db.rollback()
        return wrapped

    def login_rate_allowed():
        """Persistent, per-IP fixed-window limit for login attempts."""
        client = request.remote_addr or "unknown"
        now = int(time())
        start = now - now % LOGIN_WINDOW
        db = get_db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM login_attempts WHERE window_start < ?", (start,))
            row = db.execute(
                "SELECT attempts FROM login_attempts WHERE client = ?", (client,)
            ).fetchone()
            if row is not None and row["attempts"] >= LOGIN_LIMIT:
                return False, start + LOGIN_WINDOW - now
            db.execute("""
                INSERT INTO login_attempts (client, window_start, attempts)
                VALUES (?, ?, 1)
                ON CONFLICT(client) DO UPDATE SET attempts = attempts + 1
            """, (client, start))
        return True, 0

    @app.get("/")
    def hello():
        return jsonify({"message": "Recipe Box API", "recipes": "/recipes"})

    @app.post("/register")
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

    @app.post("/login")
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
        valid = verify_password(user["password_hash"] if user else DUMMY_HASH, password)
        if user is None or not valid:
            return error("invalid username or password", 401)
        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {
                "sub": str(user["id"]),
                "username": user["username"],
                "iat": now,
                "exp": now + timedelta(seconds=TOKEN_SECONDS),
            },
            JWT_SECRET,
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

    @app.get("/recipes")
    @optional_auth
    def list_recipes():
        db = get_db()
        if g.current_role == "admin":
            rows = db.execute("SELECT * FROM recipes ORDER BY id").fetchall()
        elif g.current_user_id is not None:
            rows = db.execute(
                "SELECT * FROM recipes WHERE is_public = 1 OR owner_id = ? ORDER BY id",
                (g.current_user_id,),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM recipes WHERE is_public = 1 ORDER BY id"
            ).fetchall()
        return jsonify([recipe_to_dict(row) for row in rows])

    @app.get("/recipes/<int:recipe_id>")
    @optional_auth
    def get_recipe(recipe_id):
        row = get_db().execute(
            "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
        ).fetchone()
        if row is None:
            return error("recipe not found", 404)
        if not row["is_public"]:
            if g.current_user_id is None:
                return error("authentication required", 401)
            if not can_manage_recipe(row):
                return error("forbidden", 403)
        return jsonify(recipe_to_dict(row))

    RECIPE_FIELDS = {"title", "ingredients", "instructions", "is_public"}

    def validate_recipe(data, creating=False):
        if not isinstance(data, dict):
            return "a JSON object is required"
        if set(data) - RECIPE_FIELDS:
            return "unsupported recipe fields; ownership is assigned by the server"
        if creating and not {"title", "ingredients"} <= set(data):
            return "title and ingredients are required"
        if not data:
            return "no updatable fields provided"
        for name in ("title", "ingredients", "instructions"):
            if name in data:
                value = data[name]
                if not isinstance(value, str):
                    return f"{name} must be a string"
                if name in {"title", "ingredients"} and not value.strip():
                    return f"{name} must not be empty"
                if len(value) > (200 if name == "title" else 10000):
                    return f"{name} is too long"
        if "is_public" in data and not isinstance(data["is_public"], bool):
            return "is_public must be a boolean"
        return None

    @app.post("/recipes")
    @require_auth
    def create_recipe():
        data = request.get_json(silent=True)
        problem = validate_recipe(data, creating=True)
        if problem:
            return error(problem, 400)
        db = get_db()
        with db:
            cur = db.execute(
                """INSERT INTO recipes
                   (title, ingredients, instructions, is_public, owner_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (data["title"], data["ingredients"], data.get("instructions", ""),
                 int(data.get("is_public", True)), g.current_user_id),
            )
            row = db.execute("SELECT * FROM recipes WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(recipe_to_dict(row)), 201

    @app.patch("/recipes/<int:recipe_id>")
    @require_recipe_owner_or_admin
    def update_recipe(recipe_id):
        data = request.get_json(silent=True)
        problem = validate_recipe(data)
        if problem:
            return error(problem, 400)
        # Column names originate only from this fixed server-side allowlist.
        fields, values = [], []
        for field in ("title", "ingredients", "instructions", "is_public"):
            if field in data:
                fields.append(f"{field} = ?")
                values.append(int(data[field]) if field == "is_public" else data[field])
        values.append(recipe_id)
        db = get_db()
        db.execute(f"UPDATE recipes SET {', '.join(fields)} WHERE id = ?", values)
        row = db.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
        db.commit()
        return jsonify(recipe_to_dict(row)), 200

    @app.delete("/recipes/<int:recipe_id>")
    @require_recipe_owner_or_admin
    def delete_recipe(recipe_id):
        db = get_db()
        db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
        db.commit()
        return "", 204

    @app.after_request
    def prevent_sensitive_response_caching(response):
        # Keep private recipes and credentials out of shared/browser caches.
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(413)
    def too_large(exception):
        return error("request body too large", 413)

    # Add missing columns automatically on startup, preserving existing data.
    with app.app_context():
        init_db()

    return app
