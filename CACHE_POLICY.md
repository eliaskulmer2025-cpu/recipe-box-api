# Cache policy

## Cached recipe list

Flask-Caching stores the JSON response for `GET /recipes` in `SimpleCache` for **30 seconds**. Anonymous visitors share a public list. Signed-in users have separate cache keys by user ID and role so private recipes stay scoped to the viewer.

## Invalidation

After a recipe creation, update, or deletion commits successfully, the service calls `cache.clear()` to clear all cached lists in the current process. Failed writes leave the cache intact.

Each worker has its own cache. Other workers may show stale data for up to 30 seconds, including after a recipe becomes private.

## Never cache

- `POST /login` — Verify credentials on every request and keep JWTs out of the cache.
- `POST /register` — Validate each signup and check for duplicate accounts.
- `GET /me` — Return the current caller’s private account information.
- `POST /recipes` — Validate each submission and create the recipe for the authenticated user.
- `PATCH /recipes/<id>` — Check current permissions before applying edits.
- `DELETE /recipes/<id>` — Verify the recipe exists and the caller can delete it.
