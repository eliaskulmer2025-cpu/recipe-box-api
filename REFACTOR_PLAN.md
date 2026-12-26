# Recipe Box API — Refactor Plan

Documentation only. The implementation remains unchanged.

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

## Target layout

Proposed feature-and-layer structure (not implemented):

```text
recipe-box-api/
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── auth/
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   ├── services.py
│   │   ├── decorators.py
│   │   └── repository.py
│   ├── users/
│   │   ├── __init__.py
│   │   ├── services.py
│   │   └── repository.py
│   ├── recipes/
│   │   ├── __init__.py
│   │   ├── routes.py
│   │   ├── services.py
│   │   ├── repository.py
│   │   └── validators.py
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py
│   │   └── migrations.py
│   ├── utils/
│   │   ├── __init__.py
│   │   └── errors.py
│   └── cli.py
├── tests/
│   ├── test_auth.py
│   └── test_recipes.py
├── .env
├── .gitignore
├── requirements.txt
├── recipes.db
├── REFACTOR_PLAN.md
└── run.py
```

The application initialization module will register routes, CLI commands, error handlers, and lifecycle hooks. Feature modules will separate HTTP handling, business logic, and database access. The local .env and database should remain excluded from version control.

## Acceptance list

Preserve the existing public API contract throughout any future refactor. JSON errors use an `error` field; 401 responses include `WWW-Authenticate: Bearer`. Responses use `Cache-Control: no-store`. Oversized request bodies produce 413 when the JSON body is read.

- **GET /** — No request body or authentication required. 200 returns a JSON object with `message` ("Recipe Box API") and `recipes` ("/recipes").
- **POST /register** — JSON object with username, email, and password; no authentication. 201 returns id, username, email, and role (user), never a password hash. 400 for invalid data, 409 for duplicate username or email, 413 for oversized body.
- **POST /login** — JSON username and password; no authentication. 200 returns id, username, role, and JWT token. 400 for invalid data, 401 for invalid credentials, 429 for too many attempts with a Retry-After header, 413 for oversized body.
- **GET /recipes** — Optional Bearer token. 200 returns an array of recipe objects (id, title, ingredients, instructions, is_public, owner_id), ordered by ID. Anonymous callers see public recipes; authenticated users also see their own private recipes; admins see all. 401 for invalid or expired supplied tokens.
- **GET /recipes/<int:recipe_id>** — Integer recipe ID in path; optional Bearer token. 200 returns a single recipe object. 401 for invalid/expired token or unauthenticated private recipe access, 403 for unauthorized private access, 404 for missing recipe.
- **POST /recipes** — Valid Bearer token and JSON title/ingredients; optional instructions and boolean is_public. 201 returns the created recipe object with server-assigned owner_id. 400 for invalid fields, 401 for missing/invalid/expired token, 413 for oversized body.
- **PATCH /recipes/<int:recipe_id>** — Integer ID, valid Bearer token, and a nonempty JSON object containing allowed recipe fields (title, ingredients, instructions, is_public). Owner or admin only. 200 returns the updated recipe object. 400 for invalid fields, 401 for missing/invalid/expired token, 403 for unauthorized access, 404 for missing recipe, 413 for oversized body.
- **DELETE /recipes/<int:recipe_id>** — Integer ID and valid Bearer token; owner or admin only. 204 returns an empty body after deletion. 401 for missing/invalid/expired token, 403 for unauthorized access, 404 for missing recipe.

**Total acceptance items: 8**
