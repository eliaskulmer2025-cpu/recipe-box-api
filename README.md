# Recipe Box API

A Flask and SQLite API for public and private recipes. Anyone can read public recipes.
Sign in to create recipes and view your own private recipes. Only owners and admins
can edit or delete a recipe. Admins can read all recipes.

## Run locally

Use Python 3.10+ from the repository root.

```sh
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python -c 'import secrets; print(secrets.token_hex(32))'
```

For a new installation, paste the generated value into `JWT_SECRET` in `.env`.
Keep an existing secret to preserve active tokens. The secret must be at least
32 bytes. `JWT_EXP_SECONDS` defaults to 3600 and must be positive.

```sh
python -m flask --app wsgi run
```

`wsgi.py` selects development mode. Startup initializes `instance/recipes.db` or the
path set by `RECIPE_DATABASE`. Back up an existing database before migration.
Keep `.env` and database files out of version control.

## Try it

In a second terminal with the virtual environment active, register a local demo
account and log in. Registration requires a password of 15–128 characters.

```sh
api=http://127.0.0.1:5000
curl -sS "$api/register" -H 'Content-Type: application/json' \
  -d '{"username":"demo","email":"demo@example.org","password":"local demo phrase 42"}'
token=$(curl -sS "$api/login" -H 'Content-Type: application/json' \
  -d '{"username":"demo","password":"local demo phrase 42"}' |
  python -c 'import json, sys; print(json.load(sys.stdin)["token"])')

curl -sS "$api/recipes" -H "Authorization: Bearer $token" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Toast","ingredients":"bread","is_public":false}'
curl -sS "$api/recipes" -H "Authorization: Bearer $token"
curl -sS "$api/recipes/mine" -H "Authorization: Bearer $token"
curl -sS "$api/recipes"
```

The authenticated list includes the private toast recipe. The anonymous list excludes it.

## Endpoints

| Method | Path | Access | Success |
|---|---|---|---|
| GET | `/` | Public | 200 API information |
| POST | `/register` | Public | 201 account |
| POST | `/login` | Public | 200 account ID, username, role and token |
| GET | `/recipes` | Optional token | 200 visible recipes |
| GET | `/recipes/mine` | Signed in | 200 own public and private recipes, even for admins |
| GET | `/recipes/<id>` | Optional token | 200 recipe |
| POST | `/recipes` | Signed in | 201 recipe |
| PATCH | `/recipes/<id>` | Owner or admin | 200 updated recipe |
| DELETE | `/recipes/<id>` | Owner or admin | 204 empty body |

Creation requires `title` and `ingredients`. Optional fields are `instructions`
(default empty) and `is_public` (default true). The server assigns ownership.
An invalid token returns 401 even on optional-token routes. Login allows 10
attempts per IP per five-minute window. A 429 response includes `Retry-After`.

## Structure and tests

`create_app()` in [app/__init__.py](app/__init__.py) serves `GET /` and
registers two Blueprints without URL prefixes.

| Route module | Blueprint | Routes |
|---|---|---|
| [app/routes/auth.py](app/routes/auth.py) | `auth_bp` | `POST /register` and `POST /login` |
| [app/routes/recipes.py](app/routes/recipes.py) | `recipes_bp` | Six routes including the owner-only list |

[The auth service](app/services/auth_service.py) validates registration and login
data, verifies credentials and issues JWTs. [User data helpers](app/data/users.py)
insert and look up accounts. [The recipe service](app/services/recipe_service.py) selects which recipes each caller can see and validates writes.
[Recipe data helpers](app/data/recipes.py) run the SQLite queries.

[app/auth.py](app/auth.py) provides password, rate limit and token verification
helpers. [app/recipes.py](app/recipes.py) handles validation, serialization and
ownership checks. Both Blueprints use the Flask-SQLAlchemy session in `app/extensions.py` and
`app/errors.py` for JSON errors.

```sh
python -m unittest discover -s tests -v
```

The 19 tests in `tests/test_api.py` use temporary databases and test signing keys.
They cover routing, account validation, JWTs, rate limits, recipe permissions,
request limits and failed updates. See the [refactor plan](REFACTOR_PLAN.md)
for the module responsibilities, test scope and endpoint error codes.
