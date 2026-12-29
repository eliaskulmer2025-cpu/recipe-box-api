from functools import wraps

from flask import Blueprint, g, jsonify, request

from .auth import optional_auth, require_auth
from .db import get_db
from .errors import error

bp = Blueprint("recipes", __name__)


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


@bp.get("/recipes")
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


@bp.get("/recipes/<int:recipe_id>")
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


@bp.post("/recipes")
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


@bp.patch("/recipes/<int:recipe_id>")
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


@bp.delete("/recipes/<int:recipe_id>")
@require_recipe_owner_or_admin
def delete_recipe(recipe_id):
    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()
    return "", 204
