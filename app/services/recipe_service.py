from ..models import insert_recipe
from ..recipes import validate_recipe


def create_recipe(data, owner_id):
    problem = validate_recipe(data, creating=True)
    if problem:
        return problem, None
    return None, insert_recipe(data, owner_id)
