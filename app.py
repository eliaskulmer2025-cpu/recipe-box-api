"""Recipe Box API — BE104 course skeleton.

A working Flask + SQLite CRUD API for recipes. It stores data perfectly —
and it trusts everyone. There is no authentication and no authorization yet.
That is the point: you will add both, lesson by lesson, in Units 2 and 3.
"""

import sqlite3

from werkzeug.security import generate_password_hash, check_password_hash

from flask import Flask, g, jsonify, request

DATABASE = "recipes.db"

app = Flask(__name__)


import os
import datetime
import jwt  # from PyJWT
from dotenv import load_dotenv

load_dotenv()
JWT_SECRET = os.getenv("JWT_SECRET")

def hash_password(plain_password: str) -> str:
    return generate_password_hash(plain_password, method="pbkdf2:sha256")


def verify_password(stored_hash: str, candidate_password: str) -> bool:
    return check_password_hash(stored_hash, candidate_password)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def recipe_to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "ingredients": row["ingredients"],
        "instructions": row["instructions"],
        "is_public": bool(row["is_public"]),
    }


@app.get("/")
def hello():
    return jsonify({"message": "Recipe Box API", "recipes": "/recipes"})


@app.post("/register")
def register():
    data = request.get_json(silent=True)

    # 1. Validate that we got a JSON body
    if not data:
        return jsonify({"error": "a JSON body is required"}), 400

    username = data.get("username")
    email = data.get("email")
    password = data.get("password")

    # 2. Validate required fields and types
    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required"}), 400

    if not isinstance(email, str) or not email.strip():
        return jsonify({"error": "email is required"}), 400

    if not isinstance(password, str) or not password:
        return jsonify({"error": "password is required"}), 400

    # 3. Hash the password
    password_hash = hash_password(password)

    # 4. Insert into the users table
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username.strip(), email.strip(), password_hash),
        )
        db.commit()
    except sqlite3.IntegrityError:
        # This means either username or email (or both) violated UNIQUE
        return jsonify({"error": "username or email already exists"}), 409

    # 5. Fetch the created user to return safe data
    row = db.execute(
        "SELECT id, username, email FROM users WHERE id = ?", (cur.lastrowid,)
    ).fetchone()

    return (
        jsonify(
            {
                "id": row["id"],
                "username": row["username"],
                "email": row["email"],
            }
        ),
        201,
    )


@app.post("/login")
def login():
    data = request.get_json(silent=True)

    # 1. Require JSON body
    if not data:
        return jsonify({"error": "a JSON body is required"}), 400

    username = data.get("username")
    password = data.get("password")

    # 2. Basic validation
    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required"}), 400

    if not isinstance(password, str) or not password:
        return jsonify({"error": "password is required"}), 400

    db = get_db()

    # 3. Look up user by username
    row = db.execute(
        "SELECT id, username, password_hash FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()

    # 4. Generic auth failure if user missing or password wrong
    if row is None or not verify_password(row["password_hash"], password):
        return jsonify({"error": "invalid username or password"}), 401

        # 5. Success: issue a signed JWT and return safe identity + token
    user_id = row["id"]
    username = row["username"]

    now = datetime.datetime.utcnow()
    payload = {
        "sub": str(user_id),          # subject must be a STRING for PyJWT 2.10+
        "username": username,
        "exp": now + datetime.timedelta(hours=1),  # token expires in 1 hour
    }

    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")

    return jsonify(
        {
            "id": user_id,
            "username": username,
            "token": token,
        }
    ), 200

@app.get("/recipes")
def list_recipes():
    rows = get_db().execute("SELECT * FROM recipes ORDER BY id").fetchall()
    return jsonify([recipe_to_dict(r) for r in rows])


@app.get("/recipes/<int:recipe_id>")
def get_recipe(recipe_id):
    row = get_db().execute(
        "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
    ).fetchone()
    if row is None:
        return jsonify({"error": "recipe not found"}), 404
    return jsonify(recipe_to_dict(row))


@app.post("/recipes")
def create_recipe():
    data = request.get_json(silent=True)
    if not data or not data.get("title") or not data.get("ingredients"):
        return jsonify({"error": "title and ingredients are required"}), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO recipes (title, ingredients, instructions, is_public)"
            " VALUES (?, ?, ?, ?)",
            (
                data["title"],
                data["ingredients"],
                data.get("instructions", ""),
                bool(data.get("is_public", True)),
            ),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "could not create recipe"}), 400

    row = db.execute(
        "SELECT * FROM recipes WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return jsonify(recipe_to_dict(row)), 201


@app.patch("/recipes/<int:recipe_id>")
def update_recipe(recipe_id):
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "a JSON body is required"}), 400

    fields = []
    values = []

    if "title" in data:
        fields.append("title = ?")
        values.append(data["title"])
    if "ingredients" in data:
        fields.append("ingredients = ?")
        values.append(data["ingredients"])
    if "instructions" in data:
        fields.append("instructions = ?")
        values.append(data["instructions"])
    if "is_public" in data:
        fields.append("is_public = ?")
        values.append(bool(data["is_public"]))

    if not fields:
        return jsonify({"error": "no updatable fields provided"}), 400

    values.append(recipe_id)

    db = get_db()
    cur = db.execute(
        f"UPDATE recipes SET {', '.join(fields)} WHERE id = ?", values
    )
    db.commit()

    if cur.rowcount == 0:
        return jsonify({"error": "recipe not found"}), 404

    row = db.execute(
        "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
    ).fetchone()
    return jsonify(recipe_to_dict(row)), 200


@app.delete("/recipes/<int:recipe_id>")
def delete_recipe(recipe_id):
    db = get_db()
    cur = db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()

    if cur.rowcount == 0:
        return jsonify({"error": "recipe not found"}), 404

    return "", 204


if __name__ == "__main__":
    app.run(debug=True)