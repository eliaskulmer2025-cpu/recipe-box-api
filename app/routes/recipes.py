from flask import Blueprint, g, jsonify, request

from ..extensions import cache
from ..middleware import login_required
from ..services import recipe_service

recipes_bp = Blueprint("recipes", __name__)


def _recipe_list_key():
    user = g.current_user
    return f"recipes:{user['id']}:{user['role']}" if user else "recipes:anonymous"


# Writes clear this process's lists. Other workers can lag by up to 30 seconds.
@recipes_bp.get("")
@cache.cached(timeout=30, make_cache_key=_recipe_list_key)
def list_recipes():
    return jsonify(recipe_service.list_recipes(g.current_user))


@recipes_bp.get("/<int:recipe_id>")
def get_recipe(recipe_id):
    return jsonify(recipe_service.get_recipe(recipe_id, g.current_user))


@recipes_bp.post("")
@login_required
def create_recipe():
    recipe = recipe_service.create_recipe(request.get_json(silent=True), g.current_user)
    return jsonify(recipe), 201


@recipes_bp.patch("/<int:recipe_id>")
@login_required
def update_recipe(recipe_id):
    data = request.get_json(silent=True)
    return jsonify(recipe_service.update_recipe(recipe_id, data, g.current_user))


@recipes_bp.delete("/<int:recipe_id>")
@login_required
def delete_recipe(recipe_id):
    recipe_service.delete_recipe(recipe_id, g.current_user)
    return "", 204
