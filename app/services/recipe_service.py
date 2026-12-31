"""Business rules for recipes: who may see, create, change and delete what.

Every read and write goes through the ORM session.
"""

from sqlalchemy.exc import IntegrityError

from ..extensions import cache, db
from ..models import Recipe, User
from . import ServiceError


def is_owner_or_admin(user, recipe):
    """Ownership is read through the relationship: the recipe's owner."""
    return user is not None and (
        recipe.owner.id == user["id"] or user["role"] == "admin"
    )


def list_recipes(user):
    """Public recipes for everyone; a logged-in user also sees their own private
    ones; an admin sees everything."""
    query = db.select(Recipe).order_by(Recipe.id)
    if user is None:
        query = query.where(Recipe.is_public == 1)
    elif user["role"] != "admin":
        query = query.where(
            (Recipe.is_public == 1) | Recipe.owner.has(User.id == user["id"])
        )
    return [recipe.to_dict() for recipe in db.session.scalars(query)]


def _find(recipe_id):
    recipe = db.session.get(Recipe, recipe_id)
    if recipe is None:
        raise ServiceError("recipe not found", 404)
    return recipe


def get_recipe(recipe_id, user):
    recipe = _find(recipe_id)
    if not recipe.is_public:
        if user is None:
            raise ServiceError("authentication required", 401)
        if not is_owner_or_admin(user, recipe):
            raise ServiceError("this recipe is private", 403)
    return recipe.to_dict()


def _commit_recipe_change():
    db.session.commit()
    # A public recipe can appear in every viewer's list, including anonymous reads.
    cache.clear()


def _commit_or_conflict():
    """Make the change permanent; a duplicate title rolls it back as a 409."""
    try:
        _commit_recipe_change()
    except IntegrityError:
        db.session.rollback()
        raise ServiceError("a recipe with that title already exists", 409)


def create_recipe(data, user):
    if not data or not data.get("title") or not data.get("ingredients"):
        raise ServiceError("title and ingredients are required", 400)
    owner = db.session.get(User, user["id"])
    if owner is None:
        # The token names a user who no longer exists: the foreign key would refuse the row.
        raise ServiceError("authentication required", 401)
    recipe = Recipe(
        title=data["title"],
        ingredients=data["ingredients"],
        instructions=data.get("instructions", ""),
        is_public=1 if data.get("is_public", True) else 0,
        owner=owner,
    )
    db.session.add(recipe)
    _commit_or_conflict()
    return recipe.to_dict()


def update_recipe(recipe_id, data, user):
    recipe = _find(recipe_id)
    if not is_owner_or_admin(user, recipe):
        raise ServiceError("you can only edit your own recipes", 403)
    if not data:
        raise ServiceError("a JSON body is required", 400)
    changed = False
    for column in ("title", "ingredients", "instructions"):
        if column in data:
            setattr(recipe, column, data[column])
            changed = True
    if "is_public" in data:
        recipe.is_public = 1 if data["is_public"] else 0
        changed = True
    if not changed:
        raise ServiceError("nothing to update", 400)
    _commit_or_conflict()
    return recipe.to_dict()


def delete_recipe(recipe_id, user):
    recipe = _find(recipe_id)
    if not is_owner_or_admin(user, recipe):
        raise ServiceError("you can only delete your own recipes", 403)
    db.session.delete(recipe)
    _commit_recipe_change()
