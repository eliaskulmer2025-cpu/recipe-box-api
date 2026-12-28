"""Shared and environment-specific Recipe Box API settings."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    DEBUG = False
    TESTING = False
    MAX_CONTENT_LENGTH = 64 * 1024
    LOGIN_LIMIT = 10
    LOGIN_WINDOW = 300


class DevelopmentConfig(Config):
    DEBUG = True

    def __init__(self):
        # Keep the existing development database or its environment override.
        path = os.getenv("RECIPE_DATABASE", str(BASE_DIR / "recipes.db"))
        self.DATABASE = str(Path(path).expanduser().resolve())


class TestingConfig(Config):
    TESTING = True
    DATABASE = str(BASE_DIR / "recipes_test.db")


class ProductionConfig(Config):
    DATABASE = str(BASE_DIR / "recipes_prod.db")


config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
