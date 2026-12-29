from functools import wraps

from flask import g

from .auth import require_auth
from .db import get_db
from .errors import error


def recipe_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": row["ingredients"],
        "instructions": row["instructions"],
        "is_public": bool(row["is_public"]),
        "owner_id": row["owner_id"],
    }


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
