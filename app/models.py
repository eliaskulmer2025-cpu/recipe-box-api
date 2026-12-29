from .db import get_db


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
        row = db.execute(
            "SELECT * FROM recipes WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return row
