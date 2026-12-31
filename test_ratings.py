import secrets
import unittest
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError

from app import create_app
from app.config import TestingConfig
from app.extensions import cache, db
from app.models import Rating, Recipe, User
from app.services.auth_service import issue_token


class RatingTests(unittest.TestCase):
    def setUp(self):
        with patch.multiple(TestingConfig, SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
                            JWT_SECRET=secrets.token_hex(32)):
            self.app = create_app("testing")
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            self.addCleanup(db.engine.dispose)
            users = [User(username=name, role=role, password_hash="unused")
                     for name, role in [("alice", "user"), ("bob", "user"), ("admin", "admin")]]
            db.session.add_all(users)
            db.session.add_all([Recipe(title=title, ingredients="Water", owner=users[0])
                                for title in ("Tea", "Soup")])
            db.session.commit()
            self.alice, self.bob, self.admin = [
                {"Authorization": "Bearer " + issue_token(u)} for u in users
            ]

    def rate(self, user, score, status=200, recipe=1):
        r = self.client.put(f"/recipes/{recipe}/rating", headers=user, json={"score": score})
        self.assertEqual(r.status_code, status, r.json)
        return r.json

    def average(self, user=None, status=200, recipe=1):
        r = self.client.get(f"/recipes/{recipe}/ratings/average", headers=user)
        self.assertEqual(r.status_code, status, r.json)
        return r.json

    def test_upsert_and_per_recipe_cache(self):
        with patch.object(cache, "set", wraps=cache.set) as save:
            empty = dict(recipe_id=1, average=None, count=0)
            self.assertEqual(self.average(), empty)
            self.assertEqual(self.average(self.bob), empty)
            save.assert_called_once_with("recipe_rating:1", empty, timeout=60)
            self.average(recipe=2)
            self.assertEqual(self.rate(self.alice, 1), dict(recipe_id=1, user_id=1, score=1))
            self.average(recipe=2)
            self.assertEqual(save.call_count, 2)
            self.assertEqual(self.average(), dict(recipe_id=1, average=1, count=1))
            self.rate(self.alice, 5)
            self.assertEqual(self.average(), dict(recipe_id=1, average=5, count=1))
            self.rate(self.bob, 2)
            self.assertEqual(self.average(), dict(recipe_id=1, average=3.5, count=2))

    def test_private_visibility_even_on_cache_hits(self):
        self.rate(self.alice, 4)
        self.average()
        r = self.client.patch("/recipes/1", headers=self.alice, json={"is_public": False})
        self.assertEqual(r.status_code, 200)
        self.average(status=401)
        self.average(self.bob, 403)
        self.rate(self.bob, 3, 403)
        self.assertEqual(self.average(self.admin)["average"], 4)
        self.rate(self.alice, 3)
        self.assertEqual(self.average(self.alice)["average"], 3)

    def test_bad_requests(self):
        self.rate(None, 4, 401)
        self.rate(self.bob, 4, 404, recipe=999)
        self.average(status=404, recipe=999)
        for score in (None, 0, 6, True, 2.5, "5"):
            self.rate(self.alice, score, 400)
        for data in ({}, [], {"score": 4, "user_id": 2}):
            r = self.client.put("/recipes/1/rating", headers=self.alice, json=data)
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.average()["count"], 0)

    def test_delete_removes_ratings(self):
        self.rate(self.bob, 5)
        self.average()
        self.assertEqual(self.client.delete("/recipes/1", headers=self.alice).status_code, 204)
        self.average(status=404)
        with self.app.app_context():
            self.assertIsNone(cache.get("recipe_rating:1"))
            self.assertIsNone(db.session.scalar(db.select(Rating)))

    def test_database_constraints(self):
        self.rate(self.alice, 4)
        with self.app.app_context():
            for uid, rid, score in [(1, 1, 3), (2, 1, 0), (2, 1, 6), (999, 1, 2), (1, 999, 2)]:
                db.session.add(Rating(user_id=uid, recipe_id=rid, score=score))
                with self.assertRaises(IntegrityError):
                    db.session.commit()
                db.session.rollback()
