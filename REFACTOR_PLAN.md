# Recipe Box API — Refactor Plan

The Blueprint refactor is implemented. The eight original HTTP routes retain their original paths and methods.

## Responsibility inventory

- Load and validate environment configuration, including the JWT secret and token lifetime.
- Configure and initialize the Flask application.
- Open, reuse, and close SQLite database connections.
- Create database tables and migrate existing schemas without deleting data.
- Register new user accounts.
- Authenticate users during login.
- Hash and verify passwords.
- Enforce password-strength rules.
- Create and verify JWT tokens.
- Handle expired tokens.
- Protect endpoints with required and optional authentication decorators.
- Enforce user roles and recipe ownership.
- Control access to public and private recipes.
- Perform recipe CRUD operations.
- Validate incoming registration, login, and recipe request data.
- Limit login attempts by client IP.
- Manage database transactions and rollbacks.
- Convert database records into JSON responses.
- Build consistent error responses and HTTP status codes.
- Provide administrative CLI commands for initialization, roles, and legacy ownership.
- Prevent sensitive response caching.
- Enforce request-body size limits.
- Start the Flask development server.

**Total distinct responsibilities: 23**

## Implemented structure

| Module | Responsibility |
|---|---|
| `wsgi.py` | Create the development application |
| `app/__init__.py` | Validate settings, register both Blueprints, serve the root route, register CLI commands, initialize SQLite and apply global response hooks and the 413 handler |
| `app/config.py` | Select database paths, request size and login limits by environment |
| `app/routes/auth.py` | Define `auth_bp`, enforce the login limit before parsing requests and translate service results into HTTP responses |
| `app/services/auth_service.py` | Validate registration and login data, hash and verify passwords through shared helpers and issue JWTs |
| `app/data/users.py` | Insert accounts and retrieve credentials for login |
| `app/services/recipe_service.py` | Select visible or owned recipes, check read permissions, validate creates and edits, and delegate writes |
| `app/data/recipes.py` | Run recipe queries and manage the write transaction for ownership checks and mutations |
| `app/routes/recipes.py` | Define `recipes_bp`, translate requests and responses for all six recipe routes |
| `app/auth.py` | Hash and verify passwords, limit login attempts, verify JWTs and provide required and optional authentication decorators |
| `app/recipes.py` | Validate and serialize recipes, check owner and admin permissions and wrap updates and deletes in write transactions |
| `app/extensions.py` | Share a Flask-SQLAlchemy extension with an app-context scoped session |
| `app/data/models.py` | Map users, recipes and login attempts |
| `app/data/schema.py` | Create missing tables and upgrade legacy columns and indexes |
| `app/errors.py` | Build JSON errors and set the Bearer challenge for 401 responses |

`create_app()` imports `auth_bp` and `recipes_bp` from `app/routes/` and registers
both without URL prefixes. Flask endpoint names include
the Blueprint name, so internal URL generation uses `url_for("auth.login")` or
`url_for("recipes.list_recipes")`. The root endpoint remains `hello`.

The factory keeps `init-db`, `make-admin` and `assign-owner` available through
the Flask CLI. Authentication reads the current role from SQLite on each
authenticated request. PATCH and DELETE check ownership inside the same
write transaction as the mutation.

## Regression coverage

Run `python -m unittest discover -s tests -v` from the repository root with
the virtual environment active. The 19 tests in `tests/test_api.py` use temporary SQLite databases.

- Routing checks cover paths, HTTP methods, trailing slashes, 404 and 405 responses.
- Account tests cover password rules, duplicate accounts, role injection and generic login failures.
- Token tests cover invalid signatures, missing claims, invalid subjects, expiration, unknown users and isolation between app instances.
- Rate-limit tests cover the IP boundary, retry delay and window reset.
- Recipe tests cover public and private reads, owner and admin access, denied writes, validation order and unchanged data after rejected updates.
- Response checks cover JSON bodies, malformed and oversized requests, cache headers, Bearer challenges and empty 204 responses.

The legacy database test checks startup migration and the `assign-owner` command.
Concurrent writes from multiple connections remain untested.

## Acceptance list

Preserve the existing public API contract throughout any future refactor. JSON errors use an `error` field; 401 responses include `WWW-Authenticate: Bearer`. Responses use `Cache-Control: no-store`. Oversized request bodies produce 413 when the JSON body is read.

- **GET /** — No request body or authentication required. 200 returns a JSON object with `message` ("Recipe Box API") and `recipes` ("/recipes").
- **POST /register** — JSON object with username, email, and password; no authentication. 201 returns id, username, email, and role (user), never a password hash. 400 for invalid data, 409 for duplicate username or email, 413 for oversized body.
- **POST /login** — JSON username and password; no authentication. 200 returns id, username, role, and JWT token. 400 for invalid data, 401 for invalid credentials, 429 for too many attempts with a Retry-After header, 413 for oversized body.
- **GET /recipes** — Optional Bearer token. 200 returns an array of recipe objects (id, title, ingredients, instructions, is_public, owner_id), ordered by ID. Anonymous callers see public recipes; authenticated users also see their own private recipes; admins see all. 401 for invalid or expired supplied tokens.
- **GET `/recipes/<int:recipe_id>`** — Integer recipe ID in path; optional Bearer token. 200 returns a single recipe object. 401 for invalid/expired token or unauthenticated private recipe access, 403 for unauthorized private access, 404 for missing recipe.
- **POST /recipes** — Valid Bearer token and JSON title/ingredients; optional instructions and boolean is_public. 201 returns the created recipe object with server-assigned owner_id. 400 for invalid fields, 401 for missing/invalid/expired token, 413 for oversized body.
- **PATCH `/recipes/<int:recipe_id>`** — Integer ID, valid Bearer token, and a nonempty JSON object containing allowed recipe fields (title, ingredients, instructions, is_public). Owner or admin only. 200 returns the updated recipe object. 400 for invalid fields, 401 for missing/invalid/expired token, 403 for unauthorized access, 404 for missing recipe, 413 for oversized body.
- **DELETE `/recipes/<int:recipe_id>`** — Integer ID and valid Bearer token; owner or admin only. 204 returns an empty body after deletion. 401 for missing/invalid/expired token, 403 for unauthorized access, 404 for missing recipe.
- **GET `/recipes/mine` (new)** — Requires a Bearer token. Returns 200 with the caller’s own public and private recipes in ID order, or an empty array. Admins see only their own recipes here. Missing, invalid or expired tokens return 401.

**Total acceptance items: 8 original routes and 1 addition.**
