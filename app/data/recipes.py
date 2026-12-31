from contextlib import contextmanager

from ..extensions import db
from .models import Recipe


def list_owned(owner_id):
    return db.session.scalars(
        db.select(Recipe).where(Recipe.owner_id == owner_id).order_by(Recipe.id)
    ).all()


def find_recipe(recipe_id):
    return db.session.get(Recipe, recipe_id)


@contextmanager
def recipe_for_write(recipe_id):
    """Lock before checking ownership. Roll back any uncommitted work on exit."""
    try:
        db.session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield find_recipe(recipe_id)
    finally:
        db.session.rollback()


def insert_recipe(data, owner_id):
    recipe = Recipe(
        title=data["title"],
        ingredients=data["ingredients"],
        instructions=data.get("instructions", ""),
        is_public=data.get("is_public", True),
        owner_id=owner_id,
    )
    try:
        db.session.add(recipe)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return recipe


def update_recipe(recipe_id, data):
    recipe = find_recipe(recipe_id)
    for field in ("title", "ingredients", "instructions", "is_public"):
        if field in data:
            setattr(recipe, field, data[field])
    db.session.commit()
    return recipe


def delete_recipe(recipe_id):
    db.session.delete(find_recipe(recipe_id))
    db.session.commit()
