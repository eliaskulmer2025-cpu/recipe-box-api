from ..data import recipes
from ..data.models import Recipe
from ..extensions import db
from ..recipes import can_manage_recipe, recipe_to_dict, validate_recipe


def list_recipes(user_id, role):
    stmt = db.select(Recipe)
    if role != "admin":
        visible = Recipe.is_public.is_(True)
        if user_id is not None:
            visible = visible | (Recipe.owner_id == user_id)
        stmt = stmt.where(visible)
    rows = db.session.scalars(stmt.order_by(Recipe.id))
    return [recipe_to_dict(row) for row in rows]


def list_my_recipes(user_id):
    # Even admins see only their own recipes on this endpoint.
    return [recipe_to_dict(row) for row in recipes.list_owned(user_id)]


def get_recipe(recipe_id, user_id, role):
    row = recipes.find_recipe(recipe_id)
    if row is None:
        return "recipe not found", 404
    if not row.is_public:
        if user_id is None:
            return "authentication required", 401
        if not can_manage_recipe(row, user_id, role):
            return "forbidden", 403
    return recipe_to_dict(row), 200


def create_recipe(data, owner_id):
    problem = validate_recipe(data, creating=True)
    if problem:
        return problem, None
    return None, recipes.insert_recipe(data, owner_id)


def update_recipe(recipe_id, data):
    problem = validate_recipe(data)
    if problem:
        return problem, None
    return None, recipes.update_recipe(recipe_id, data)


def delete_recipe(recipe_id):
    recipes.delete_recipe(recipe_id)
