from sqlalchemy.exc import IntegrityError

from ..extensions import db
from .models import LoginAttempt, User


class DuplicateUserError(Exception):
    """The username or email is already registered."""


def insert_user(username, email, password_hash):
    user = User(username=username, email=email, password_hash=password_hash, role="user")
    try:
        with db.session.begin():
            db.session.add(user)
            db.session.flush()
            return dict(id=user.id, username=user.username, email=user.email, role=user.role)
    except IntegrityError as exc:
        raise DuplicateUserError from exc


def find_user_for_login(username):
    return db.session.scalar(db.select(User).where(User.username == username))


def record_login_attempt(client, start, limit):
    with db.session.begin():
        # The initial DELETE acquires SQLite's write lock before checking the count.
        db.session.execute(db.delete(LoginAttempt).where(LoginAttempt.window_start < start))
        row = db.session.get(LoginAttempt, client)
        if row is None:
            db.session.add(LoginAttempt(client=client, window_start=start, attempts=1))
        elif row.attempts >= limit:
            return False
        else:
            row.attempts += 1
        return True
