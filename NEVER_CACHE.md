# Endpoints that must never be cached (Unit 2 Lesson 8)

| Endpoint | Why it must never be cached |
|---|---|
| POST /login | Every call checks a password and issues a new token; a cached answer would hand one caller's token to another. |
| POST /register | Creates an account; a cached 201 would claim an account was created when it wasn't. |
| GET /me | The answer is the caller's own identity; one cached copy would show one user's identity to everyone. |
| GET /users | Admin-only; a cached copy could be served without the admin check running. |
| GET /recipes | The answer depends on who is asking (a user also sees their own private recipes, an admin sees all). |
| GET /recipes/<id> | A private recipe is only for its owner or an admin, and an edit must show up at once. |
| POST, PATCH, DELETE /recipes... | Writes change data; they are never cached, and they clear /recipes/stats. |
| PUT /recipes/<id>/rating | Each submission must authenticate the caller, validate the score and save it. |

The public statistics response and per-recipe rating aggregates use caching.
The rating endpoint checks visibility on every request. See CACHING_NOTES.md.
