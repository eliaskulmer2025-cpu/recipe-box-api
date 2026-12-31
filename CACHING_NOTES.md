# Caching notes (Unit 2 Lesson 7)

## What is cached
GET /recipes/stats: the public-recipe statistics (count, per-owner counts,
average number of ingredients). It reads every public recipe on every call, so
its cost grows with the data. Cached for 60 seconds with SimpleCache under the
key `recipe_stats`.

## Measure it
Run the same request twice and compare the times (the first call is cold, the
second is served from the cache; `computed_at` stays the same while cached):

```
curl -s -o /dev/null -w "%{time_total}\n" http://127.0.0.1:5000/recipes/stats
curl -s -o /dev/null -w "%{time_total}\n" http://127.0.0.1:5000/recipes/stats
```

## What freshness we traded away
For up to 60 seconds after a recipe is created, edited, made private or
deleted, /recipes/stats can still show the old numbers. That is acceptable for
statistics: nobody acts on an exact count, and nothing private is in them (they
count public recipes only, so one cached copy is safe to serve to every
caller). Since Lesson 8, every recipe create, edit and delete clears the cached
copy at once (`_recipes_changed` in `app/services/recipe_service.py`), so a
write followed by a read is always correct; the 60-second timeout is now only
a backstop.

## Not cached
The recipe list and single recipes: their answers depend on who is asking
(private recipes), and an edit must show up at once.

## Rating averages

GET /recipes/<id>/ratings/average checks visibility before reading the aggregate
under `recipe_rating:<id>`. A 60-second timeout limits repeated aggregation.
Successful rating writes and recipe deletions evict that recipe's entry after
commit. SimpleCache is process-local, so other workers can retain stale
aggregates until expiry.
