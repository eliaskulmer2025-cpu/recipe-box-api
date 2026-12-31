"""Initialize new databases and preserve the two supported legacy migrations."""

from sqlalchemy import inspect

from ..extensions import db


def initialize_schema():
    db.create_all()
    # create_all skips existing tables, including any missing columns and indexes.
    with db.engine.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        inspector = inspect(conn)
        users = {c["name"] for c in inspector.get_columns("users")}
        recipes = {c["name"] for c in inspector.get_columns("recipes")}
        if not {"id", "username", "email", "password_hash"} <= users:
            raise RuntimeError("Existing users schema differs; inspect it before migrating.")
        if not {"id", "title", "ingredients", "instructions", "is_public"} <= recipes:
            raise RuntimeError("Existing recipes schema differs; inspect it before migrating.")
        if "role" not in users:
            conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user' "
                "CHECK (role IN ('user', 'admin'))"
            )
        if "owner_id" not in recipes:
            # Legacy rows remain unassigned until the CLI confirms an owner.
            conn.exec_driver_sql("ALTER TABLE recipes ADD COLUMN owner_id INTEGER REFERENCES users(id)")
        conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS users_username_unique ON users(username)")
        conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique ON users(email)")
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS recipes_owner_idx ON recipes(owner_id)")
