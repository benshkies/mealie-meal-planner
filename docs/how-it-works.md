# How it works

## The button

1. The service checks Home Assistant every few seconds. It only makes outgoing connections, so no
   port is opened.
2. On a tap, it reads your recipes, the planner and recent meals from Mealie. It leaves out recipes
   used recently, non-dinners and, unless you trust your existing recipes, any that fail the food scan.
3. It sends them to Claude, which runs with no tools and can only return a plan as data. The Mealie
   and Home Assistant tokens are not passed to it.
4. The service checks the plan: right dates, real recipes, no repeats, leftovers after a cooked night.
   If something is wrong, Claude gets one more try.
5. The draft appears on the page and your phones. Nothing has been saved yet.

| Choice | What happens |
|---|---|
| Approve | Saves dinners, tag fixes and, if the switch is on, the shopping list |
| Tap meals, then Swap marked meals | Replaces only those nights, plus leftovers that depend on them |
| Redo all / Try again | Makes a new draft |
| Cancel | Throws the draft away |

A night that got a dinner in the meantime is left alone. After saving, First day moves to the day
after the plan.

## Deleting a dinner

Every minute the service compares the Mealie planner with what it saw before. If an upcoming dinner
is gone for two minutes, Claude works out which shopping items only that recipe needed, and the
service removes them from Mealie and Alexa. You get a notification with **Undo**.

- It only removes items the service added itself, not ones you typed or the Claude Code skill added.
- Shared or uncertain items stay.
- This is the one change made without asking. Set `cleanup_when_dinner_deleted` to `false` to stop it.

## What is sent to Claude

Recipe names, ingredients and steps, tags, categories, planned and recent meals, shopping list items
the service added, your household rules, and anything you type under Requests. Each draft counts
toward your Claude usage.

## Security

- `.env` holds two tokens. The Home Assistant one is an administrator's, so keep the file readable
  only by you (`chmod 600`) and never commit it. `.gitignore` already excludes it and `config.json`.
- Anyone who can use the Home Assistant page can plan, approve and cancel.
- The service keeps its state in `/var/lib/mealplan-button/state.json`.
