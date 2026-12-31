from app.extensions import db


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('user', 'admin')"),
        {"sqlite_autoincrement": True},
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.Text, nullable=False, unique=True)
    email = db.Column(db.Text, nullable=False, unique=True)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(db.Text, nullable=False, server_default="user")
    recipes = db.relationship("Recipe", back_populates="owner")


class Recipe(db.Model):
    __tablename__ = "recipes"
    __table_args__ = (
        db.Index("recipes_owner_idx", "owner_id"),
        {"sqlite_autoincrement": True},
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.Text, nullable=False)
    ingredients = db.Column(db.Text, nullable=False)
    instructions = db.Column(db.Text, nullable=False, server_default="")
    is_public = db.Column(db.Boolean(create_constraint=True), nullable=False, server_default=db.text("1"))
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    owner = db.relationship("User", back_populates="recipes")


class LoginAttempt(db.Model):
    __tablename__ = "login_attempts"

    client = db.Column(db.Text, primary_key=True)
    window_start = db.Column(db.Integer, nullable=False)
    attempts = db.Column(db.Integer, nullable=False)
