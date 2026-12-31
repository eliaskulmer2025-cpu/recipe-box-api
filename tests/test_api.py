import os
import tempfile
import unittest
from unittest.mock import patch

import jwt

from app import create_app
from app.config import TestingConfig
from app.extensions import db


class ApiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.secret = "test-only-" * 4
        with patch.dict(os.environ, JWT_SECRET=self.secret, JWT_EXP_SECONDS="3600"), \
                patch.object(TestingConfig, "DATABASE", folder.name + "/test.db"):
            self.app = create_app("testing")
        with self.app.app_context():
            self.addCleanup(db.engine.dispose)
        self.client = self.app.test_client()

    def check(self, method, path, status, body, headers=None, **kwargs):
        response = self.client.open(path, method=method, headers=headers, **kwargs)
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        if status == 401:
            self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        if status == 204:
            self.assertEqual(response.data, b"")
        else:
            self.assertEqual(response.get_json(), body)
        return response

    def account(self, name, uid):
        credentials = dict(username=name, password="long test phrase 42")
        email = name + "@example.org"
        self.check("POST", "/register", 201, dict(id=uid, username=name, email=email, role="user"),
                   json=dict(credentials, email=email))
        response = self.client.post("/login", json=credentials)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        data = response.get_json()
        token = data.pop("token")
        self.assertEqual(data, dict(id=uid, username=name, role="user"))
        claims = jwt.decode(token, self.secret, algorithms=["HS256"])
        self.assertEqual(claims["sub"], str(uid))
        self.assertEqual(claims["exp"] - claims["iat"], 3600)
        return {"Authorization": "Bearer " + token}

    def test_recipes(self):
        self.check("GET", "/", 200, dict(message="Recipe Box API", recipes="/recipes"))
        owner = self.account("owner", 1)
        other = self.account("other", 2)
        recipe = dict(title="Soup", ingredients="Water")
        result = dict(recipe, id=1, owner_id=1, instructions="", is_public=True)
        path = "/recipes/1"
        self.check("POST", "/recipes", 401, dict(error="missing or invalid token"), json=recipe)
        self.check("POST", "/recipes", 201, result, owner, json=recipe)
        self.check("GET", "/recipes", 200, [result])
        self.check("GET", path, 200, result)
        result["is_public"] = False
        self.check("PATCH", path, 200, result, owner, json={"is_public": False})
        self.check("GET", path, 401, dict(error="authentication required"))
        self.check("GET", "/recipes", 200, [], other)
        self.check("GET", "/recipes", 200, [result], owner)
        for method in ("GET", "PATCH", "DELETE"):
            self.check(method, path, 403, dict(error="forbidden"), other)
        self.check("PATCH", path, 400, dict(error="unsupported recipe fields; ownership is assigned by the server"),
                   owner, json={"owner_id": 2})
        runner = self.app.test_cli_runner()
        self.assertEqual(runner.invoke(args=["make-admin", "other"]).exit_code, 0)
        self.check("GET", path, 200, result, other)
        self.check("DELETE", path, 204, None, other)
        self.check("GET", path, 404, dict(error="recipe not found"))

    def test_invalid_requests(self):
        self.check("POST", "/register", 400, dict(error="unsupported registration fields"), json={"role": "admin"})
        self.check("POST", "/register", 413, dict(error="request body too large"), json={"x": "a" * 65536})
        self.check("GET", "/recipes", 401, dict(error="missing or invalid token"), {"Authorization": "Bearer bad"})
        expired = jwt.encode({"sub": "1", "exp": 1}, self.secret, algorithm="HS256")
        self.check("GET", "/recipes", 401, dict(error="token expired, please log in again"),
                   {"Authorization": "Bearer " + expired})

    @patch("app.auth.time.time", return_value=3001)
    def test_rate_limit(self, clock):
        for _ in range(10):
            self.check("POST", "/login", 400, dict(error="username is required"), json={})
        response = self.check("POST", "/login", 429, dict(error="too many login attempts; try again later"), json={})
        self.assertEqual(response.headers["Retry-After"], "299")
        self.check("POST", "/login", 400, dict(error="username is required"), json={},
                   environ_overrides={"REMOTE_ADDR": "192.0.2.1"})
        clock.return_value = 3300
        self.check("POST", "/login", 400, dict(error="username is required"), json={})

    def test_route_contract(self):
        expected = {
            "/": {"GET", "HEAD", "OPTIONS"},
            "/login": {"POST", "OPTIONS"},
            "/register": {"POST", "OPTIONS"},
            "/recipes": {"GET", "HEAD", "OPTIONS", "POST"},
            "/recipes/mine": {"GET", "HEAD", "OPTIONS"},
            "/recipes/<int:recipe_id>": {"GET", "HEAD", "OPTIONS", "PATCH", "DELETE"},
        }
        actual = {}
        for rule in self.app.url_map.iter_rules():
            actual.setdefault(rule.rule, set()).update(rule.methods)
        self.assertEqual(actual, expected)
        for method, path, status in [("GET", "/recipes/", 404), ("PUT", "/recipes/1", 405)]:
            response = self.client.open(path, method=method)
            self.assertEqual(response.status_code, status)
            self.assertEqual(response.mimetype, "text/html")
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_registration_policy_and_duplicates(self):
        user = dict(username="alice", email="alice@example.org", password="long test phrase 42")
        for password, message in [
            ("x" * 14, "password must contain 15–128 characters"),
            ("x" * 129, "password must contain 15–128 characters"),
            (" " * 15, "choose a less common password"),
            ("PASSWORDPASSWORD", "choose a less common password"),
            ("ALICE@EXAMPLE.ORG", "password must differ from account details"),
        ]:
            with self.subTest(message=message, length=len(password)):
                self.check("POST", "/register", 400, dict(error=message),
                           json=dict(user, password=password))
        self.account("alice", 1)
        for change in [dict(username="bob"), dict(email="other@example.org")]:
            self.check("POST", "/register", 409, dict(error="username or email already exists"),
                       json=dict(user, **change))

    def test_login_errors_do_not_distinguish_unknown_accounts(self):
        self.account("alice", 1)
        for name in ("alice", "unknown"):
            self.check("POST", "/login", 401, dict(error="invalid username or password"),
                       json=dict(username=name, password="incorrect"))

    def test_invalid_tokens_on_public_and_protected_routes(self):
        self.account("alice", 1)
        valid = dict(sub="1", exp=4102444800)
        tokens = [
            jwt.encode(valid, "different-key-" * 4, algorithm="HS256"),
            jwt.encode({"sub": "1"}, self.secret, algorithm="HS256"),
            jwt.encode({"exp": valid["exp"]}, self.secret, algorithm="HS256"),
        ]
        for subject in [1, "0", "-1", "１", "9223372036854775808", "2"]:
            tokens.append(jwt.encode(dict(valid, sub=subject), self.secret, algorithm="HS256"))
        for index, token in enumerate(tokens):
            for method in ("GET", "POST"):
                with self.subTest(index=index, method=method):
                    self.check(method, "/recipes", 401, dict(error="missing or invalid token"),
                               {"Authorization": "Bearer " + token})

    def test_write_authorization_before_validation(self):
        owner = self.account("alice", 1)
        other = self.account("bob", 2)
        data = dict(title="Tea", ingredients="Water")
        saved = dict(data, id=1, instructions="", owner_id=1, is_public=True)
        self.check("POST", "/recipes", 201, saved, owner, json=data)
        for method in ("PATCH", "DELETE"):
            self.check(method, "/recipes/99", 401, dict(error="missing or invalid token"))
            self.check(method, "/recipes/99", 404, dict(error="recipe not found"), owner)
            self.check(method, "/recipes/1", 403, dict(error="forbidden"), other)
        self.check("GET", "/recipes/1", 200, saved, other)
        self.check("DELETE", "/recipes/1", 204, None, owner)

    def test_recipe_validation_and_rollback(self):
        owner = self.account("alice", 1)
        self.check("POST", "/recipes", 400, dict(error="title and ingredients are required"),
                   owner, json={"title": "Soup"})
        data = dict(title="a" * 200, ingredients="b" * 10000)
        saved = dict(data, id=1, instructions="", owner_id=1, is_public=True)
        self.check("POST", "/recipes", 201, saved, owner, json=data)
        for payload, message in [
            ([], "a JSON object is required"),
            ({}, "no updatable fields provided"),
            ({"title": " "}, "title must not be empty"),
            ({"title": "a" * 201}, "title is too long"),
            ({"ingredients": "b" * 10001}, "ingredients is too long"),
            ({"instructions": None}, "instructions must be a string"),
            ({"title": "Changed", "is_public": 1}, "is_public must be a boolean"),
        ]:
            with self.subTest(message=message):
                self.check("PATCH", "/recipes/1", 400, dict(error=message), owner, json=payload)
        self.check("PATCH", "/recipes/1", 413, dict(error="request body too large"),
                   owner, json={"instructions": "a" * 65536})
        self.check("GET", "/recipes/1", 200, saved, owner)
        self.check("PATCH", "/recipes/1", 200, dict(saved, title="Updated"),
                   owner, json={"title": "Updated"})

    def test_malformed_json(self):
        for path in ("/register", "/login"):
            self.check("POST", path, 400, dict(error="a JSON object is required"),
                       data="{", content_type="application/json")

    def test_app_instances_keep_separate_signing_keys(self):
        first = self.account("alice", 1)
        # Share the database so only the signing key distinguishes these apps.
        with patch.dict(os.environ, JWT_SECRET="second-test-key-" * 3, JWT_EXP_SECONDS="60"), \
                patch.object(TestingConfig, "DATABASE", self.app.config["DATABASE"]):
            second_app = create_app("testing")
        with second_app.app_context():
            self.addCleanup(db.engine.dispose)
        second = second_app.test_client()
        response = second.get("/recipes", headers=first)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json(), dict(error="missing or invalid token"))
        self.check("GET", "/recipes", 200, [], first)

    def test_login_limit_precedes_body_parsing(self):
        oversized = {"password": "x" * 65536}
        with patch("app.auth.time.time", return_value=3001):
            self.check("POST", "/login", 413, dict(error="request body too large"), json=oversized)
            for _ in range(9):
                self.check("POST", "/login", 400, dict(error="username is required"), json={})
            response = self.check("POST", "/login", 429,
                                  dict(error="too many login attempts; try again later"), json=oversized)
            self.assertEqual(response.headers["Retry-After"], "299")

    def test_recipe_creation_limits_and_ownership(self):
        owner = self.account("alice", 1)
        self.check("POST", "/recipes", 413, dict(error="request body too large"),
                   owner, json={"title": "a" * 65536})
        self.check("POST", "/recipes", 400,
                   dict(error="unsupported recipe fields; ownership is assigned by the server"),
                   owner, json=dict(title="Soup", ingredients="Water", owner_id=2))
        self.check("GET", "/recipes", 200, [], owner)

    def test_mixed_recipe_visibility_and_order(self):
        alice = self.account("alice", 1)
        bob = self.account("bob", 2)
        rows = []
        for uid, headers, public in [(1, alice, False), (2, bob, True), (2, bob, False)]:
            data = dict(title="Tea", ingredients="Water", is_public=public)
            row = dict(data, owner_id=uid, instructions="", id=len(rows) + 1)
            self.check("POST", "/recipes", 201, row, headers, json=data)
            rows.append(row)
        self.check("GET", "/recipes", 200, [rows[1]])
        self.check("GET", "/recipes", 200, rows[:2], alice)
        self.check("GET", "/recipes", 200, rows[1:], bob)
        runner = self.app.test_cli_runner()
        self.assertEqual(runner.invoke(args=["make-admin", "alice"]).exit_code, 0)
        self.check("GET", "/recipes", 200, rows, alice)
        self.check("PATCH", "/recipes/3", 200, dict(rows[2], title="Coffee"),
                   alice, json={"title": "Coffee"})

    def test_mine_requires_authentication(self):
        for headers in (None, {"Authorization": "Bearer bad"}):
            self.check("GET", "/recipes/mine", 401, dict(error="missing or invalid token"), headers)
        expired = jwt.encode({"sub": "1", "exp": 1}, self.secret, algorithm="HS256")
        self.check("GET", "/recipes/mine", 401, dict(error="token expired, please log in again"),
                   {"Authorization": "Bearer " + expired})

    def test_mine_only_returns_owned_recipes_even_for_admins(self):
        alice = self.account("alice", 1)
        bob = self.account("bob", 2)
        self.check("GET", "/recipes/mine", 200, [], alice)
        rows = []
        for uid, headers, public in [(1, alice, True), (2, bob, True),
                                     (1, alice, False), (2, bob, False)]:
            data = dict(title="Tea", ingredients="Water", is_public=public)
            row = dict(data, owner_id=uid, instructions="", id=len(rows) + 1)
            self.check("POST", "/recipes", 201, row, headers, json=data)
            rows.append(row)
        self.check("GET", "/recipes/mine", 200, rows[::2], alice)
        self.check("GET", "/recipes/mine?owner_id=1", 200, rows[1::2], bob)
        runner = self.app.test_cli_runner()
        self.assertEqual(runner.invoke(args=["make-admin", "alice"]).exit_code, 0)
        self.check("GET", "/recipes/mine", 200, rows[::2], alice)

    def test_invalid_token_rejected_before_recipe_lookup(self):
        for method in ("GET", "PATCH", "DELETE"):
            self.check(method, "/recipes/1", 401, dict(error="missing or invalid token"),
                       {"Authorization": "Bearer bad"})

    def test_recipe_insert_rolls_back_on_invalid_owner(self):
        from sqlalchemy.exc import IntegrityError
        from app.data.recipes import insert_recipe
        from app.data.models import Recipe

        self.account("alice", 1)
        data = dict(title="Tea", ingredients="Water")
        with self.app.app_context():
            with self.assertRaises(IntegrityError):
                insert_recipe(data, 999)
            row = insert_recipe(data, 1)
            saved = db.session.execute(db.select(Recipe.id, Recipe.owner_id)).all()
            self.assertEqual([tuple(r) for r in saved], [(row.id, 1)])

    def test_legacy_schema_and_owner_assignment(self):
        from sqlalchemy import create_engine

        path = self.app.config["DATABASE"] + ".legacy"
        engine = create_engine("sqlite:///" + path)
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, email TEXT, password_hash TEXT)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE recipes (id INTEGER PRIMARY KEY, title TEXT, ingredients TEXT, "
                "instructions TEXT, is_public INTEGER)"
            )
            conn.exec_driver_sql("INSERT INTO users VALUES (1, 'alice', 'alice@example.org', 'unused')")
            conn.exec_driver_sql("INSERT INTO recipes VALUES (1, 'Tea', 'Water', '', 1)")
        engine.dispose()
        with patch.object(TestingConfig, "DATABASE", path), patch.dict(os.environ, JWT_SECRET=self.secret):
            legacy = create_app("testing")
        with legacy.app_context():
            self.addCleanup(db.engine.dispose)
        runner = legacy.test_cli_runner()
        self.assertEqual(runner.invoke(args=["init-db"]).exit_code, 0)
        client = legacy.test_client()
        self.assertEqual(client.get("/recipes/1").json["owner_id"], None)
        args = ["assign-owner", "1", "alice"]
        self.assertEqual(runner.invoke(args=args).exit_code, 0)
        self.assertNotEqual(runner.invoke(args=args).exit_code, 0)
        self.assertEqual(client.get("/recipes/1").json,
                         dict(id=1, owner_id=1, title="Tea", ingredients="Water",
                              instructions="", is_public=True))
