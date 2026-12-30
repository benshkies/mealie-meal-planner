# Troubleshooting

Start with the log: `journalctl -u mealplan-button -n 50`

| Problem | Likely cause |
|---|---|
| "Expecting value: line 1 column 1" | A wrong address in `.env`, often because of a comment after the value. systemd reads the comment as part of it |
| "Claude did not run" | Claude Code isn't logged in for the service's user, or isn't found. Set `claude.path` |
| "No settings file" | Copy `config.example.json` to `config.json` |
| "No recipe in Mealie is available" | Everything was used recently, isn't a dinner, or fails the food scan. Add recipes, lower `lookback_days`, or see `trust_existing_recipes` |
| "Mealie has no shopping list called …" | Create it, or change `shopping.list` |
| The page says "Waiting for the meal plan service…" | The service isn't running or can't reach Home Assistant |
| Cards show "Custom element doesn't exist" | Install Mushroom, button-card and card-mod in HACS, then refresh the browser |
| No phone notification | Check the names in `home_assistant.phones` |
| Alexa wasn't updated | The Alexa list is `unavailable`. Reload Alexa Media Player; if that doesn't help, log in to Amazon again |
| A new Mealie list isn't in Home Assistant | Reload the Mealie integration |
| Dates are a day off | Set `TZ` in the service file |

After changing `config.json` or `.env`, run `sudo systemctl restart mealplan-button`.

To check a plan file by hand: `python3 scripts/mealie_week.py check week.json`
