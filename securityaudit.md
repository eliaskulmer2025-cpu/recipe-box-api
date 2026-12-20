# Security Audit – 2026-12-20

## 1. Password Storage

- DB: SQLite (`recipes.db`), table: `users`.
- Column: `password_hash TEXT NOT NULL`.
- Sample: `test_owner` has `password_hash` starting with `pbkdf2:sha256:600000$...` (no plaintext passwords stored).

**Verdict:** ✅ Passwords are stored as hashes, not plaintext.

---

## 2. Authentication Checks

### Anonymous request

- Request: `POST /recipes` with no `Authorization` header.
- Response: `401 UNAUTHORIZED`, `{"error":"missing or invalid token"}`.
- DB: no recipe with title `"Should Fail"`.

### Invalid token

- Request: `POST /recipes` with `Authorization: Bearer this.is.not.a.valid.token`.
- Response: `401 UNAUTHORIZED`, `{"error":"missing or invalid token"}`.
- DB: no recipe with title `"Invalid Token Test"`.

**Verdict:** ✅ Anonymous and invalid-token writes are rejected and do not change data.

---

## 3. Authorization & Ownership

### Setup

- Users:
  - `test_owner` → role `user`, id 5.
  - `test_stranger` → role `user`, id 6.
  - `test_admin` → role `admin`, id 7 (via `make-admin`).
- Tokens:
  - `OWNER_TOKEN`, `STRANGER_TOKEN`, `ADMIN_TOKEN` obtained via `POST /login`.

### Owner actions

- Request: `POST /recipes` with `OWNER_TOKEN`, body includes `title: "Ownership Test"`, `is_public: false`.
- Response: `201 CREATED`, `{"id": 4, ...}`.

- Request: `PATCH /recipes/4` with `OWNER_TOKEN`, `{"title":"Owner Updated Recipe"}`.
- Response: `200 OK`.
- DB: recipe `id = 4` has `title = "Owner Updated Recipe"`, `owner_id = 5`.

**Verdict:** ✅ Owner can create and update their own recipe.

### Non-owner actions

- Request: `PATCH /recipes/4` with `STRANGER_TOKEN`, `{"title":"Unauthorized Update"}`.
- Response: `403 FORBIDDEN`, `{"error":"forbidden"}`.

- Request: `DELETE /recipes/4` with `STRANGER_TOKEN`.
- Response: `403 FORBIDDEN`, `{"error":"forbidden"}`.

- DB after both: recipe `id = 4` still exists and remains owned by user id 5.

**Verdict:** ✅ Non-owners are blocked with `403` and cannot modify or delete others’ recipes.

### Admin actions

- Request: `PATCH /recipes/4` with `ADMIN_TOKEN`, `{"title":"Admin Updated Recipe"}`.
- Response: `200 OK` (title updated).

- Request: `DELETE /recipes/4` with an allowed identity (owner or admin).
- Response: `204 NO CONTENT`.

**Verdict:** ✅ Admin has the intended elevated access.

---

## 4. Regression Checks (Old Exploits)

- Anonymous / invalid-token recipe creation: now `401`, no data created.
- Cross-user update/delete of recipes: now `403`, no data changed.
- Any previous open endpoints without auth: now protected behind auth middleware.

**Overall Verdict:** ✅ API passes end-to-end security review for
- safe storage
- authentication
- authorization
- data integrity