# Setup

Steps 1–3 give you the Claude Code skill. Steps 4–7 add the Home Assistant button.

## 1. Mealie

1. If you don't run Mealie yet, start from [`mealie/compose.example.yaml`](../mealie/compose.example.yaml).
2. Add recipes. The planner only picks from what's there, so have a few weeks' worth of dinners.
3. Create a shopping list called `Shopping` (or put your list's name in `shopping.list` later).
4. Create an API token in your Mealie user profile, under API Tokens.

## 2. Install the skill

```
git clone https://github.com/benshkies/mealie-meal-planner.git
cd mealie-meal-planner
mkdir -p ~/.claude/skills
cp -r skill/weekly-meal-plan ~/.claude/skills/
cd ~/.claude/skills/weekly-meal-plan
cp .env.example .env
chmod 600 .env
cp config.example.json config.json
```

Edit `.env` with your addresses and tokens. Don't put comments after a value. Never commit this file.

## 3. Settings

Edit `config.json`. **Set `avoid` before anything else: it is empty by default, so nothing is checked.**

| Setting | Meaning |
|---|---|
| `household.servings` | Servings per dinner |
| `household.avoid` | Any of `gluten`, `nuts`, `eggs`, `dairy`, `soy`, `fish`, `shellfish`, `sesame` |
| `household.avoid_words` | Other foods, each with the words to look for: `{"mushrooms": ["mushroom", "shiitake"]}` |
| `household.trust_existing_recipes` | `false`: the button never offers a recipe that fails the keyword scan. `true`: your recipes may list ordinary ingredients you always swap, and the plan names the swap |
| `household.weeknight_minutes` | Time limit Monday to Thursday |
| `household.leftover_nights` | Leftover nights per week, such as `"1-2"` or `"0"` |
| `household.notes` | Other rules in plain words |
| `planning.lookback_days` | Don't repeat a recipe used in this many days |
| `planning.skip_categories` | Recipes filed only under these Mealie categories aren't dinners |
| `shopping.list` | Name of the Mealie shopping list |
| `shopping.automatic` | Skill only: add the list without asking. The button has its own switch on the page |
| `shopping.cleanup_when_dinner_deleted` | Take a deleted dinner's ingredients off the lists |
| `home_assistant.mealie_todo` | The Mealie list's entity in Home Assistant |
| `home_assistant.alexa_todo` | The Alexa list's entity, or `""` for no Alexa |
| `home_assistant.phones` | Phones to notify, such as `["mobile_app_my_phone"]`. Any of them can approve |
| `home_assistant.theme` | Theme for the page, or `""` for your default |
| `home_assistant.nav_chips` | Links to your other dashboards in a bar at the bottom of the page |
| `claude.model`, `claude.path` | Model to plan with, and the path to `claude` if it isn't found |

Check it, then try the skill by typing `/weekly-meal-plan` in Claude Code:

```
python3 scripts/common.py
```

A misspelled setting or food is an error on purpose, so a typo can't switch off a check.

## 4. Home Assistant

1. Add the **Mealie** integration (Settings → Devices & services). Find your list's entity, usually
   `todo.mealie_shopping`.
2. In HACS, install **Mushroom**, **button-card** and **card-mod**.
3. Install the companion app. The phone's name for `phones` is the part after `notify.` in
   **Tools → Actions** (called Developer Tools before 2026.8).
4. From an administrator account, create a long-lived access token (your profile → Security) and put
   it in `.env`.
5. Optional theme: copy `homeassistant/themes/midnight-glass.yaml` to `themes/` in your Home Assistant
   config folder, make sure `configuration.yaml` has the lines below, restart, and set `"theme": "midnight-glass"`.

   ```yaml
   frontend:
     themes: !include_dir_merge_named themes
   ```

## 5. Alexa (optional)

1. Install **Alexa Media Player** through HACS and log in to Amazon.
2. Find your shopping list's entity, such as `todo.<account>_shopping_list`, and put it in `alexa_todo`.

## 6. Create the page and helpers

The first command only reports; the second makes the changes.

```
cd ~/.claude/skills/weekly-meal-plan
set -a; . ./.env; set +a
python3 scripts/ha_setup.py
python3 scripts/ha_setup.py --write
```

After changing the theme or `nav_chips`, run it with `--write --update-dashboard`. That replaces any
edits you made to the page by hand, and saves the old layout to a file in the current folder first.

## 7. Start the service

Do a full dry run first. It asks Claude for a real plan but writes nothing:

```
python3 scripts/mealplan_button.py --test
```

Edit `systemd/mealplan-button.service` in the repository: replace `YOUR_USER` and set `TZ` to your
time zone. Claude Code must be logged in as that user. Then, from the repository folder:

```
sudo cp systemd/mealplan-button.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mealplan-button
systemctl status mealplan-button
```

Open **Meal plan** in the Home Assistant sidebar and tap **Plan this week's meals**.

## Uninstall

```
sudo systemctl disable --now mealplan-button
python3 scripts/ha_setup.py --write --remove
```

The second command needs the `.env` values loaded, as in step 6. It removes the page, helpers,
automation and Alexa script. Plans and lists in Mealie stay.
