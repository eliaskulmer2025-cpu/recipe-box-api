from flask import Blueprint, g, jsonify, request

from ..auth import optional_auth, require_auth
from ..db import get_db
from ..errors import error
from ..recipes import (
    can_manage_recipe,
    recipe_to_dict,
    require_recipe_owner_or_admin,
    validate_recipe,
)

recipes_bp = Blueprint("recipes", __name__)


@recipes_bp.get("/recipes")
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


@recipes_bp.get("/recipes/<int:recipe_id>")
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


@recipes_bp.post("/recipes")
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


@recipes_bp.patch("/recipes/<int:recipe_id>")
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


@recipes_bp.delete("/recipes/<int:recipe_id>")
@require_recipe_owner_or_admin
def delete_recipe(recipe_id):
    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()
    return "", 204
