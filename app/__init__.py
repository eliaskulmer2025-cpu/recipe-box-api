from flask import Flask, jsonify

from .config import config_by_name
from .extensions import cache, db, limiter, migrate
from .middleware import load_current_user
from .services import ServiceError


def handle_service_error(error):
    return jsonify({"error": error.message}), error.status


def create_app(config_name="development"):
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])
    if not app.config.get("JWT_SECRET"):
        raise RuntimeError(
            "JWT_SECRET is not set. Copy .env.example to .env and put a long random secret in it."
        )

    db.init_app(app)
    migrate.init_app(app, db)
    cache.init_app(app, config={
        "CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 60,
    })
    limiter.init_app(app)
    app.before_request(load_current_user)
    app.register_error_handler(ServiceError, handle_service_error)

    from .routes.auth import auth_bp
    from .routes.recipes import recipes_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(recipes_bp, url_prefix="/recipes")
    return app
