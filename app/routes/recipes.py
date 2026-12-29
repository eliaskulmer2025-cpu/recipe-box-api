from flask import Blueprint, g, jsonify, request

from ..auth import optional_auth, require_auth
from ..errors import error
from ..recipes import recipe_to_dict, require_recipe_owner_or_admin
from ..services import recipe_service

recipes_bp = Blueprint("recipes", __name__)


@recipes_bp.get("/recipes")
@optional_auth
def list_recipes():
    return jsonify(recipe_service.list_recipes(g.current_user_id, g.current_role))


@recipes_bp.get("/recipes/mine")
@require_auth
def list_my_recipes():
    return jsonify(recipe_service.list_my_recipes(g.current_user_id))


@recipes_bp.get("/recipes/<int:recipe_id>")
@optional_auth
def get_recipe(recipe_id):
    recipe, status = recipe_service.get_recipe(recipe_id, g.current_user_id, g.current_role)
    if status != 200:
        return error(recipe, status)
    return jsonify(recipe)


@recipes_bp.post("/recipes")
@require_auth
def create_recipe():
    data = request.get_json(silent=True)
    problem, row = recipe_service.create_recipe(data, g.current_user_id)
    if problem:
        return error(problem, 400)
    return jsonify(recipe_to_dict(row)), 201


@recipes_bp.patch("/recipes/<int:recipe_id>")
@require_recipe_owner_or_admin
def update_recipe(recipe_id):
    data = request.get_json(silent=True)
    problem, row = recipe_service.update_recipe(recipe_id, data)
    if problem:
        return error(problem, 400)
    return jsonify(recipe_to_dict(row)), 200


@recipes_bp.delete("/recipes/<int:recipe_id>")
@require_recipe_owner_or_admin
def delete_recipe(recipe_id):
    recipe_service.delete_recipe(recipe_id)
    return "", 204
