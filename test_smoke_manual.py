import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from app import create_app
from app.config import DevelopmentConfig
from app.db import get_db, init_db


def user_counts(dev_path):
    query = "SELECT COUNT(*) FROM users"
    with closing(sqlite3.connect(dev_path.as_uri() + "?mode=ro", uri=True)) as dev:
        dev_count = dev.execute(query).fetchone()[0]
    return dev_count, get_db().execute(query).fetchone()[0]


if __name__ == "__main__":
    app = create_app("testing")
    print("TESTING DB:", app.config["DATABASE"])
    dev_path = Path(DevelopmentConfig().DATABASE)
    if dev_path.samefile(app.config["DATABASE"]):
        raise RuntimeError("Development and testing share a database.")

    with app.app_context():
        init_db()
        dev_before, test_before = user_counts(dev_path)

    client = app.test_client()
    username = "isolation_" + secrets.token_hex(8)
    credentials = {"username": username, "password": secrets.token_hex(16)}
    resp = client.post(
        "/register",
        json={**credentials, "email": f"{username}@example.com"},
    )
    print("REGISTER STATUS:", resp.status_code)
    print("REGISTER BODY:", resp.get_json())

    login_resp = client.post("/login", json=credentials)
    login_body = login_resp.get_json()
    if "token" in login_body:
        login_body["token"] = "[redacted]"
    print("LOGIN STATUS:", login_resp.status_code)
    print("LOGIN BODY:", login_body)

    with app.app_context():
        dev_after, test_after = user_counts(dev_path)
    print(f"DEV USERS ({dev_path.name}): {dev_before} -> {dev_after}")
    print(f"TEST USERS (recipes_test.db): {test_before} -> {test_after}")
