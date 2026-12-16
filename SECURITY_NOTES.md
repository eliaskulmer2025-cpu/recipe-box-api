

# Security notes

2026-12-16

- Anonymous `GET /recipes` returned all recipes, including one with `"is_public": false` titled "Secret family hot sauce". Status: 200 OK.
- Anonymous `PATCH /recipes/3` changed the title of the non-public recipe to "Totally not secret anymore hot sauce". Status: 200 OK. Follow-up `GET /recipes/3` returned the updated title.
- Anonymous `DELETE /recipes/3` removed that recipe. Status: 204 NO CONTENT. Follow-up `GET /recipes` showed only recipes with ids 1 and 2.# Security notes
