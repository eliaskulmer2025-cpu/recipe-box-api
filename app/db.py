import sqlite3

from flask import current_app, g


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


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
