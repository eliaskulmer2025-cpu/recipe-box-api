"""Application factory for the Recipe Box API."""

import os

import click
from dotenv import load_dotenv
from flask import Flask, jsonify
from sqlalchemy import URL, event

from . import auth
from .config import BASE_DIR, config_map
from .data.models import Recipe, User
from .data.schema import initialize_schema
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
        SQLALCHEMY_ENGINE_OPTIONS={"connect_args": {"timeout": 10}},
        SQLALCHEMY_DATABASE_URI=URL.create("sqlite", database=app.config["DATABASE"]),
        JWT_SECRET=JWT_SECRET,
        JWT_EXP_SECONDS=TOKEN_SECONDS,
        DUMMY_HASH=auth.hash_password("unused-dummy-password"),
    )
    db.init_app(app)

    # SQLite requires foreign keys to be enabled for each connection.
    with app.app_context():
        @event.listens_for(db.engine, "connect")
        def enable_foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys = ON").close()

    from .routes.auth import auth_bp
    from .routes.recipes import recipes_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(recipes_bp)

    @app.cli.command("init-db")
    def init_db_command():
        initialize_schema()
        click.echo("Database initialized.")

    @app.cli.command("make-admin")
    @click.argument("username")
    def make_admin(username):
        """Promote an existing account locally; no public route can set roles."""
        with db.session.begin():
            user = db.session.scalar(db.select(User).where(User.username == username))
            if user is None:
                raise click.ClickException("User not found.")
            user.role = "admin"
        click.echo("Admin role assigned.")

    @app.cli.command("assign-owner")
    @click.argument("recipe_id", type=int)
    @click.argument("username")
    def assign_owner(recipe_id, username):
        """Assign a legacy, unowned recipe to a confirmed owner."""
        with db.session.begin():
            user_id = db.session.scalar(db.select(User.id).where(User.username == username))
            if user_id is None:
                raise click.ClickException("User not found.")
            result = db.session.execute(
                db.update(Recipe)
                .where(Recipe.id == recipe_id, Recipe.owner_id.is_(None))
                .values(owner_id=user_id)
            )
            if result.rowcount != 1:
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
        initialize_schema()

    return app
