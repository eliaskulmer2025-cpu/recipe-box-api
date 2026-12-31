"""Users and recipes, as ORM model classes. All data access goes through these."""

from .extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.Text, nullable=False, unique=True)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(db.Text, nullable=False, default="user")

    recipes = db.relationship("Recipe", back_populates="owner")

    def to_dict(self):
        # Never include password_hash in a response.
        return {"id": self.id, "username": self.username, "role": self.role}

    def __repr__(self):
        return f"<User {self.id} {self.username}>"


class Recipe(db.Model):
    __tablename__ = "recipes"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.Text, nullable=False, unique=True)
    ingredients = db.Column(db.Text, nullable=False)
    instructions = db.Column(db.Text, nullable=False, default="")
    prep_time_minutes = db.Column(db.Integer, nullable=True)
    is_public = db.Column(db.Integer, nullable=False, default=1)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    owner = db.relationship("User", back_populates="recipes")

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "ingredients": self.ingredients,
            "instructions": self.instructions,
            "prep_time_minutes": self.prep_time_minutes,
            "is_public": bool(self.is_public),
            "user_id": self.user_id,
        }

    def __repr__(self):
        return f"<Recipe {self.id} {self.title}>"
