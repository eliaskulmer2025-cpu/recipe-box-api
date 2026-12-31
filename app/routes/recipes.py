from flask import Blueprint, g, jsonify, request

from ..extensions import cache
from ..middleware import login_required
from ..services import recipe_service

recipes_bp = Blueprint("recipes", __name__)


@recipes_bp.get("")
def list_recipes():
    return jsonify(recipe_service.list_recipes(g.current_user))


@recipes_bp.get("/stats")
@cache.cached(timeout=60, key_prefix="recipe_stats")
def recipe_stats():
    # Cached for 60 seconds: public data only, so one cached copy serves everyone.
    # Every recipe write clears it (recipe_service._recipes_changed).
    return jsonify(recipe_service.recipe_stats())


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


@recipes_bp.get("/<int:recipe_id>/ratings/average")
def rating_average(recipe_id):
    return jsonify(recipe_service.rating_average(recipe_id, g.current_user))


@recipes_bp.put("/<int:recipe_id>/rating")
@login_required
def put_rating(recipe_id):
    data = request.get_json(silent=True)
    return jsonify(recipe_service.put_rating(recipe_id, data, g.current_user))
