from contextlib import contextmanager

from ..db import get_db


def list_all():
    return [dict(row) for row in get_db().execute("SELECT * FROM recipes ORDER BY id")]


def list_visible(user_id):
    rows = get_db().execute(
        "SELECT * FROM recipes WHERE is_public = 1 OR owner_id = ? ORDER BY id",
        (user_id,),
    )
    return [dict(row) for row in rows]


def list_owned(owner_id):
    rows = get_db().execute(
        "SELECT * FROM recipes WHERE owner_id = ? ORDER BY id", (owner_id,)
    )
    return [dict(row) for row in rows]


def find_recipe(recipe_id):
    row = get_db().execute(
        "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
    ).fetchone()
    return dict(row) if row is not None else None


@contextmanager
def recipe_for_write(recipe_id):
    """Hold the write lock from the ownership check until commit or rollback."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        yield find_recipe(recipe_id)
    finally:
        if db.in_transaction:
            db.rollback()


def insert_recipe(data, owner_id):
    """Insert a validated recipe and return its database row."""
    db = get_db()
    with db:
        cur = db.execute(
            """INSERT INTO recipes
               (title, ingredients, instructions, is_public, owner_id)
               VALUES (?, ?, ?, ?, ?)""",
            (data["title"], data["ingredients"], data.get("instructions", ""),
             int(data.get("is_public", True)), owner_id),
        )
        return find_recipe(cur.lastrowid)


def update_recipe(recipe_id, data):
    # Column names originate only from this fixed server-side allowlist.
    fields, values = [], []
    for field in ("title", "ingredients", "instructions", "is_public"):
        if field in data:
            fields.append(f"{field} = ?")
            values.append(int(data[field]) if field == "is_public" else data[field])
    values.append(recipe_id)
    db = get_db()
    db.execute(f"UPDATE recipes SET {', '.join(fields)} WHERE id = ?", values)
    row = find_recipe(recipe_id)
    db.commit()
    return row


def delete_recipe(recipe_id):
    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()
