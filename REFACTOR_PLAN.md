# Refactor plan: Recipe Box API

The refactor changes nothing a client can see. Every request below must give the
same status code and the same body before and after (demo data from init_db.py).

## Acceptance list

| # | Request | Expect |
|---|---|---|
| 1 | GET / | 200 |
| 2 | GET /recipes (no token) | 200, public recipes only |
| 3 | GET /recipes/3 (no token, private) | 401 |
| 4 | POST /login alice with a wrong password | 401 |
| 5 | POST /register with a 5-character password | 400 |
| 6 | POST /register a new user | 201 |
| 7 | POST /register the same user again | 409 |
| 8 | GET /me as alice | 200 |
| 9 | GET /me (no token) | 401 |
| 10 | GET /users as bob | 403 |
| 11 | GET /users as admin | 200 |
| 12 | GET /recipes as alice | 200, public + her private one |
| 13 | GET /recipes as admin | 200, all recipes |
| 14 | GET /recipes/3 as bob | 403 |
| 15 | GET /recipes/3 as alice | 200 |
| 16 | GET /recipes/99 | 404 |
| 17 | POST /recipes (no token) | 401 |
| 18 | POST /recipes as alice without ingredients | 400 |
| 19 | POST /recipes as alice | 201 |
| 20 | POST /recipes as alice, same title | 409 |
| 21 | PATCH /recipes/4 as bob | 403 |
| 22 | PATCH /recipes/4 as alice | 200 |
| 23 | PATCH /recipes/4 as alice with no known field | 400 |
| 24 | DELETE /recipes/4 as bob | 403 |
| 25 | DELETE /recipes/4 as admin | 204 |
| 26 | GET /me with "Authorization: Token abc" | 401 |
| 27 | GET /me with a token that does not verify | 401 |

## Smoke check (mid-unit lessons)

Register a user, log in as that user, list recipes with the token.

## Recipe ratings

- `PUT /recipes/<id>/rating` lets a signed-in user submit or replace one score from 1 to 5 per visible recipe. Migration `6126b8101610` adds the ratings table.
- `GET /recipes/<id>/ratings/average` checks visibility before reading the average and count. In `app/services/recipe_service.py`, `rating_average()` caches these values in SimpleCache under `recipe_rating:<id>` for 60 seconds.
- After a rating write or recipe deletion commits, call `cache.delete(_rating_key(recipe_id))` to invalidate that recipe in the current process. Other workers keep their own entries until expiry.
