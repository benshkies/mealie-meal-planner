# Mealie meal planner

Plan a week of dinners with one tap in Home Assistant. Claude picks meals from the recipes you
already have in [Mealie](https://mealie.io), you approve them on your phone, and the plan and
shopping list are saved to Mealie and, if you like, Alexa.

There are two ways to use it, and they work separately:

- **In Claude Code:** a skill you run by typing `/weekly-meal-plan`. Needs only Mealie.
- **In Home Assistant:** a Meal plan page with a button, backed by a small service.

## What it does

- Uses your existing recipes and doesn't repeat one from the last 45 days
- Respects the foods you avoid, your servings and your weeknight time limit
- Leaves nights alone that already have a dinner
- Lets you swap single meals, redo the whole week, or cancel
- Makes a combined shopping list, with a switch to turn it off
- Suggests fixes for wrong recipe tags and categories
- Shows a four-week calendar with the next open night
- When you delete a planned dinner in Mealie, takes its ingredients off the lists unless another
  planned recipe needs them, with an Undo button

> **Allergies:** the food checks are a keyword scan plus Claude's judgment. They can miss things.
> Always read the recipe and the label yourself.

## How it fits together

```
Home Assistant page or phone ──> mealplan_button.py ──> Claude (no tools, returns a plan)
            ^                          │
            └── draft to approve ──────┤
                                       └── after Approve ──> Mealie planner + shopping list ──> Alexa
```

More in [docs/how-it-works.md](docs/how-it-works.md).

## Get started

Follow [docs/setup.md](docs/setup.md). You need:

- Mealie with some recipes in it, and an API token
- Claude Code, installed and logged in, on a Linux machine that is always on
- Python 3.12 or newer (nothing else to install)
- For the button: Home Assistant with the Mealie integration, the companion app on your phone, and
  three dashboard cards from HACS
- For Alexa: the Alexa Media Player custom integration

Tested with Mealie 3.33, Home Assistant 2026.12 and Claude Code 2.1.358.

## What's in here

| Folder | Contents |
|---|---|
| `skill/weekly-meal-plan/` | The skill: `SKILL.md`, settings, allergen notes and all scripts |
| `homeassistant/` | Helpers, automation, script, dashboard and theme as YAML |
| `systemd/` | The service file for the button |
| `mealie/` | A minimal Docker Compose file, if you don't have Mealie yet |
| `examples/` | A filled-in settings file for a gluten-, nut- and egg-free home |
| `docs/` | Setup, how it works, troubleshooting |
| `tests/` | Tests for the allergen checker: `python3 -m unittest discover tests` |

## License

MIT. Not affiliated with Mealie, Home Assistant, Amazon or Anthropic.
