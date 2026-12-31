import secrets
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app import create_app
from app.config import DevelopmentConfig
from app.data.models import User
from app.extensions import db


def user_counts(dev_engine):
    query = db.select(db.func.count()).select_from(User)
    with dev_engine.connect() as dev:
        return dev.scalar(query), db.session.scalar(query)


if __name__ == "__main__":
    app = create_app("testing")
    print("TESTING DB:", app.config["DATABASE"])
    dev_path = Path(DevelopmentConfig().DATABASE)
    if not dev_path.is_file():
        raise RuntimeError("Initialize the development database with flask --app wsgi init-db first.")
    if dev_path.samefile(app.config["DATABASE"]):
        raise RuntimeError("Development and testing share a database.")
    dev_engine = create_engine(
        f"sqlite:///{dev_path.as_uri()}?mode=ro&uri=true", poolclass=NullPool
    )

    with app.app_context():
        db.create_all()
        dev_before, test_before = user_counts(dev_engine)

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
        dev_after, test_after = user_counts(dev_engine)
        db.engine.dispose()
    print(f"DEV USERS ({dev_path.name}): {dev_before} -> {dev_after}")
    print(f"TEST USERS ({Path(app.config['DATABASE']).name}): {test_before} -> {test_after}")
    if resp.status_code != 201 or login_resp.status_code != 200 or not login_resp.json.get("token"):
        raise RuntimeError("Registration or login failed.")
    if dev_after != dev_before or test_after != test_before + 1:
        raise RuntimeError("Unexpected user counts after registration.")
