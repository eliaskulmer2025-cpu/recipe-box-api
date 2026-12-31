import secrets
import unittest
from unittest.mock import patch

from app import create_app
from app.config import TestingConfig
from app.extensions import db
from app.services import recipe_service


class RecipeCacheTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(TestingConfig, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
                            JWT_SECRET=secrets.token_hex(32)):
            app = create_app("testing")
        with app.app_context():
            db.create_all()
            self.addCleanup(db.engine.dispose)
        self.client = app.test_client()
        self.owner = self.login("alice")
        self.other = self.login("bob")

    def login(self, name):
        credentials = dict(username=name, password=secrets.token_hex(16))
        self.assertEqual(self.client.post("/register", json=credentials).status_code, 201)
        token = self.client.post("/login", json=credentials).json["token"]
        return {"Authorization": "Bearer " + token}

    def check_lists(self, owner_rows, other_rows):
        for headers, expected in [(self.owner, owner_rows), (self.other, other_rows), ({}, other_rows)]:
            response = self.client.get("/recipes", headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, expected)

    def test_refresh_after_each_write(self):
        self.check_lists([], [])
        created = self.client.post("/recipes", headers=self.owner,
                                   json=dict(title="Tea", ingredients="Water"))
        self.assertEqual(created.status_code, 201)
        self.check_lists([created.json], [created.json])
        path = f"/recipes/{created.json['id']}"
        edited = self.client.patch(path, headers=self.owner, json={"is_public": False})
        self.assertEqual(edited.status_code, 200)
        self.check_lists([edited.json], [])
        self.assertEqual(self.client.delete(path, headers=self.owner).status_code, 204)
        self.check_lists([], [])

    def test_cache_hit_survives_rejected_writes(self):
        data = dict(title="Tea", ingredients="Water")
        created = self.client.post("/recipes", headers=self.owner, json=data)
        path = f"/recipes/{created.json['id']}"
        with patch.object(recipe_service, "list_recipes", wraps=recipe_service.list_recipes) as query:
            self.check_lists([created.json], [created.json])
            self.assertEqual(query.call_count, 3)
            self.assertEqual(self.client.post("/recipes", headers=self.owner, json=data).status_code, 409)
            self.assertEqual(self.client.delete(path, headers=self.other).status_code, 403)
            self.check_lists([created.json], [created.json])
            self.assertEqual(query.call_count, 3)
