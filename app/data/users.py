import sqlite3

from ..db import get_db


class DuplicateUserError(Exception):
    """The username or email is already registered."""


def insert_user(username, email, password_hash):
    db = get_db()
    try:
        with db:
            cur = db.execute(
                "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'user')",
                (username, email, password_hash),
            )
            row = db.execute(
                "SELECT id, username, email, role FROM users WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
    except sqlite3.IntegrityError as exc:
        raise DuplicateUserError from exc
    return dict(row)


def find_user_for_login(username):
    row = get_db().execute(
        "SELECT id, username, password_hash, role FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    return dict(row) if row is not None else None
