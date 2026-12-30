---
name: weekly-meal-plan
description: Plan a week of dinners from the recipes in Mealie, respecting the household's food rules, and put them on the Mealie meal planner and shopping list (and Alexa, through Home Assistant). Use when asked to plan the week's dinners, make a meal plan, or fill the Mealie meal planner.
---

# Weekly meal plan → Mealie

Plans 7 dinners from recipes already in Mealie and produces one `week.json`. The bundled
`scripts/mealie_week.py` then tags the recipes and puts them on the meal planner. New
recipes (schema.org Recipe JSON) are written only when the user asks for them.

## Household rules (always apply)

They live in this skill's `config.json`, never in this file. Before planning, run
`python3 scripts/common.py` to print them: foods to avoid, servings, weeknight time limit,
leftover nights and notes. If it says there is no settings file, help the user copy
`config.example.json` to `config.json` and fill it in first; don't guess their allergies.

- **Foods to avoid are strict.** Read the matching sections of `references/allergens.md`
  before writing any recipe. It lists hidden sources and safe swaps.
- **`trust_existing_recipes`**: if true, the household's own recipes may list an ordinary
  ingredient they routinely swap, so don't reject those; name the swap instead. If false,
  every recipe must pass as written. New recipes must always pass as written.
- **Double batches** are written for twice the servings, so the ingredient amounts (and any
  shopping list made from them) are correct.
- **A leftover night** is its own entry with no recipe linked (see week.json format).

## Workflow

1. **Ask what's needed for this week**, in one short message (skip what the user already said):
   - Week start date (default: the next Monday). Always confirm it as an explicit range
     ("Mon Dec 21 – Sun Dec 27"). If today is a Monday, ask whether they mean today or
     next week: "this Monday" has been misread before.
   - Nights they won't cook (eating out, events)
   - Anything on hand to use up, or requests
2. **Existing recipes only, unless the user says otherwise.** Read the library from Mealie
   with GET requests (`/api/recipes?perPage=-1`, then `/api/recipes/{slug}` for candidates).
   Use only recipes that pass the household rules (check ingredients and steps, not just
   tags). If too few pass, say so and ask before writing a new recipe.
   - **No repeats from the last `planning.lookback_days` days** (45 by default). Before choosing meals, GET
     `/api/households/mealplans?start_date=<week start - lookback_days>&end_date=<week end>&perPage=-1`
     and exclude every recipe on it, including meals written as plain titles or
     "Leftovers: ..." notes. Don't use a recipe twice in the new week either.
   - **Fix wrong tags and categories on the recipes you review.** Compare them with the
     ingredients and steps (e.g. tagged vegetarian but contains beef, `gluten-free` with
     regular flour, a dinner filed under lunch, or none at all). Prefer tags and categories
     that already exist in Mealie, and keep the correct ones. List the fixes by recipe name
     (old → new) with the plan, so the step 7 yes covers them too. Apply with PATCH
     `/api/recipes/{slug}`, sending the full `tags` / `recipeCategory` lists (objects with
     id, name, slug) because PATCH replaces the whole list. Then verify with GET.
3. **Draft the plan** as a short table: Day | Dinner | Time | New/Reuse/Leftovers.
   Use each meal's full name, never just a slug or JSON.
   Vary proteins and cuisines, and don't repeat a main protein on back-to-back nights.
   Get a yes or changes before writing full recipes.
4. **Write `week.json`** in the format below. New recipes are full schema.org Recipes.
5. **Run the allergen check:** `python3 scripts/mealie_week.py check week.json`.
   Fix every flag (swap the ingredient or add the right qualifier, like "certified
   gluten-free"). Do not deliver a file with flags.
6. **Look before uploading (read-only).** The skill's `.env` holds `MEALIE_URL` and
   `MEALIE_TOKEN`, so Claude can reach Mealie directly. With GET requests only, check that
   Mealie responds, whether any new recipe name already exists (upload would reuse it),
   and what is already on the planner for the target week. Plan around the user's own
   entries; never overwrite or delete them. The allergen check can run before any file is
   written: `python3 scripts/mealie_week.py check /dev/stdin <<'EOF' ... EOF`.
7. **Save and upload, with approval.** Show the table of dates and meal names first, then
   the exact commands, so the user never has to read the JSON to see the meals. Wait for a
   yes, even after "just upload it". Include the tag and
   category fixes from step 2 in the same request:
   ```
   # save to ~/week-<start>.json, then:
   cd ~/.claude/skills/weekly-meal-plan && set -a && . ./.env && set +a && python3 scripts/mealie_week.py upload ~/week-<start>.json
   ```
   Upload once: a second run reuses the recipes but duplicates the planner entries.
   If `.env` is missing, deliver week.json and give the user these commands instead.
8. **Verify with GET requests:** every date is on the planner; each recipe has its
   ingredients, steps, servings (`recipeServings`) and tags. Reply with the plan table
   and a combined "label check" list of packaged items to verify when shopping.
9. **Make the shopping list and add it to Mealie**, once step 8 passes. If
   `shopping.automatic` in config.json is true, that is the user's standing approval for
   steps 9 and 10, so don't ask first. It covers only adding items; deleting or checking
   off items still needs a yes. If it is false, show the list and ask.
   - Cover only the dinners being cooked this week, including ingredients marked "for
     leftovers night". Skip the user's own entries and anything outside the week.
   - Combine amounts across recipes, round to buyable units, and group by section:
     Meat, Produce, Dairy, Cans & jars, Dry goods, Frozen.
   - Leave out staples: salt, pepper, cooking oils, dried herbs and spices, sugar,
     honey, cornstarch, bay leaves. Put pantry items that might run out (rice, sauces,
     spice blends, vinegars, milk) under "(if out)", optional heat under
     "(optional)", and add "(check label…)" to packaged allergen-risk items.
   - Get the id of the list named in `shopping.list` from GET /api/households/shopping/lists and check what is
     already open on it, so a rerun doesn't add items twice. Show the list in chat and
     mention any overlap. Add via POST /api/households/shopping/items/create-bulk, as items like
     {shoppingListId, note, quantity: 0, isFood: false, checked: false, position: i}.
     quantity 0 keeps a stray "1" off each line.
10. **Send to Alexa right after step 9**, under the same approval. Skip this step if
    `home_assistant.alexa_todo` in config.json is empty. Home Assistant (`HA_URL`, `HA_TOKEN`
    in `.env`) has the Mealie integration (`home_assistant.mealie_todo`) and Alexa Media Player
    (`home_assistant.alexa_todo`). `script.send_mealie_list_to_alexa` copies the *unchecked*
    Mealie items to Alexa, one way and add-only, skipping items already open on Alexa; it
    never deletes or checks anything off.
    - First check (read-only) that the Alexa list isn't `unavailable`. If it is, add the
      items to Mealie only and say so (see Home Assistant quirks).
    - After the Mealie items are added, refresh Home Assistant's copy of the list:
      POST $HA_URL/api/services/homeassistant/update_entity
      {"entity_id": "<mealie_todo>"}, then wait a few seconds.
    - Run the script: POST $HA_URL/api/services/script/send_mealie_list_to_alexa `{}`.
    - Verify with `todo.get_items` on the Alexa list and report how many items were
      added. If the user has said not to use Alexa, do the Mealie part only.

## week.json format

```json
{
  "week_start": "2026-12-28",
  "days": [
    {"date": "2026-12-28", "kind": "new", "tags": ["Quick", "Mild"], "recipe": { ...schema.org Recipe... }},
    {"date": "2026-12-29", "kind": "existing", "slug": "sheet-pan-chicken-fajitas", "tags": ["Quick"]},
    {"date": "2026-12-30", "kind": "new", "tags": ["Double Batch"], "recipe": { ... }},
    {"date": "2026-12-31", "kind": "leftovers", "of_date": "2026-12-30"},
    {"date": "2027-01-01", "kind": "skip", "note": "Eating out"}
  ]
}
```

- `kind`: `new` | `existing` | `leftovers` | `skip`. Every date in the week appears once.
- `existing` needs the recipe's `slug` from Mealie; also set `name` to its full name. Its
  ingredients get checked if you include `recipeIngredient` (copy them from Mealie);
  always do that.
- `leftovers` never links a recipe, so a shopping-list automation reading the meal
  plan won't buy the ingredients twice.
- The script adds an allergen-free tag (`Gluten-Free`, `Nut-Free`, ...) for each food in
  `household.avoid`, only when the day's ingredients are included and pass the scan. `tags`
  adds extra ones.

## Recipe JSON (for `kind: new`)

```json
{
  "@context": "https://schema.org",
  "@type": "Recipe",
  "name": "One-Pan Chicken & Rice",
  "description": "Mild, weeknight one-pan dinner. Label check: chicken broth (GF), tamari (GF).",
  "recipeYield": "4 servings",
  "prepTime": "PT10M",
  "cookTime": "PT25M",
  "totalTime": "PT35M",
  "recipeCategory": ["Dinner"],
  "recipeCuisine": "American",
  "recipeIngredient": ["1.5 lb boneless chicken thighs", "1 cup long-grain white rice", "..."],
  "recipeInstructions": [
    {"@type": "HowToStep", "text": "..."}
  ]
}
```

- Times are ISO 8601 durations. Ingredient lines are plain strings with quantities first.
- `description` always ends with `Label check:` and the packaged items to verify
  (or `Label check: none` when everything is whole, unprocessed food).
- The example is for a gluten-free home. Write qualifiers into the ingredient line itself: "certified gluten-free rolled oats",
  "gluten-free tamari", "egg-free gluten-free penne". The checker reads these.

## Script reference (`scripts/mealie_week.py`, Python 3 stdlib only)

- `export [-o library.json]` — dump name, slug, tags, and ingredients of every Mealie recipe.
- `check week.json` — offline allergen scan; exits 1 if anything is flagged.
- `upload week.json [--dry-run] [--allow-flagged]` — check, then for each day: reuse
  (by slug, or by an exact name match already in Mealie) or create the recipe, add tags,
  and create the dinner meal-plan entry. `--dry-run` makes no API calls.
- `scripts/common.py` prints the household rules from config.json.
- Env: `MEALIE_URL`, `MEALIE_TOKEN` (Mealie → User → API Tokens). Works with both the
  newer `/api/households/mealplans` and older `/api/groups/mealplans` endpoints.

The keyword scan is a safety net, not a guarantee; the recipe author (you) is
responsible for the rules in `references/allergens.md`.

## Mealie quirks (seen on v3.33)

- The planner opens on the current week. If the user says it's empty, check which
  week they're looking at before changing anything.
- Move a planner entry: GET /api/households/mealplans/{id}, change `date`, PUT it back.
- JSON import leaves `totalTime` empty, and `recipeYield` ends up in `recipeServings`.
- Existing tags are matched case-insensitively; missing ones are created.

## Home Assistant quirks (seen on 2026.12)

- If the Alexa list or Echos are `unavailable`, Alexa Media Player has probably failed
  setup. Reloading the integration (Settings → Devices & services → Alexa Media Player → ⋮ →
  Reload) can fix it. If a reload doesn't help, the user has to log in to Amazon again in the Home Assistant UI.
- A new Mealie shopping list only shows up in Home Assistant after the Mealie
  integration is reloaded. A deleted list leaves an `unavailable` entity behind, which
  has to be removed under Settings → Entities.
- On Home Assistant OS, read logs with GET /api/hassio/core/logs/latest.
