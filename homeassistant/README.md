# Home Assistant files

`ha_setup.py` creates all of this for you through the Home Assistant API (see
[docs/setup.md](../docs/setup.md)). These files are for reading, or for adding things by hand.

| File | What it is |
|---|---|
| `helpers.yaml` | The button, text boxes, start date, shopping switch and 7 swap switches |
| `automation.yaml` | Passes taps on the phone notification to the planner service |
| `script.yaml` | Copies the Mealie shopping list to Alexa (one way, add only) |
| `dashboard.yaml` | The Meal plan page. Paste into a dashboard's raw configuration editor |
| `themes/midnight-glass.yaml` | Optional dark theme the page was designed with |
| `home-dashboard-chip.yaml` | Optional "Meals" shortcut for your own dashboard |

They were generated from `examples/config.gluten-nut-egg-free.json`, so replace
`todo.YOUR_ACCOUNT_shopping_list` in `script.yaml`. To regenerate them from your own settings:

```
python3 scripts/ha_setup.py --export some-folder    # needs PyYAML
```

`sensor.meal_plan_draft` and `sensor.meal_plan_calendar` aren't here because the service publishes
them. Until it runs, the calendar says "Waiting for the meal plan service…".
