"""Application factory for the Recipe Box API."""

import os

import click
from dotenv import load_dotenv
from flask import Flask, jsonify
from sqlalchemy import URL

from . import auth
from .config import BASE_DIR, config_map
from .db import close_db, get_db, init_db
from .errors import error
from .extensions import db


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

    app.config.update(
        SQLALCHEMY_DATABASE_URI=URL.create("sqlite", database=app.config["DATABASE"]),
        JWT_SECRET=JWT_SECRET,
        JWT_EXP_SECONDS=TOKEN_SECONDS,
        DUMMY_HASH=auth.hash_password("unused-dummy-password"),
    )
    db.init_app(app)

    from .routes.auth import auth_bp
    from .routes.recipes import recipes_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(recipes_bp)
    app.teardown_appcontext(close_db)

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

    @app.get("/")
    def hello():
        return jsonify({"message": "Recipe Box API", "recipes": "/recipes"})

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
