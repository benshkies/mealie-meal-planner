"""Settings and the allergen keyword scan, shared by every script. Standard library only."""
import json
import os
import pathlib
import re
import sys

SKILL = pathlib.Path(__file__).resolve().parents[1]
CONFIG_PATH = pathlib.Path(os.environ.get("MEALPLAN_CONFIG", SKILL / "config.json"))

DEFAULTS = {
    "household": {"servings": 2, "avoid": [], "avoid_words": {}, "trust_existing_recipes": False,
                  "weeknight_minutes": 40, "leftover_nights": "1-2", "notes": []},
    "planning": {"lookback_days": 45, "skip_categories": ["dessert", "breakfast", "sides"]},
    "shopping": {"list": "Shopping", "automatic": True, "cleanup_when_dinner_deleted": True},
    "home_assistant": {"mealie_todo": "todo.mealie_shopping", "alexa_todo": "", "phones": [],
                       "theme": "", "nav_chips": []},
    "claude": {"model": "sonnet", "path": ""},
}

GF = r"(gluten[- ]free|\bgf\b)"
EF = r"(egg[- ]free|eggless|vegan)"
NF = r"(nut[- ]free)"
DF = r"(dairy[- ]free|non[- ]?dairy|vegan|plant[- ]based)"
PLANT = "".join(f"(?<!{x} )" for x in ("coconut", "oat", "almond", "soy", "rice", "cashew", "hemp", "pea"))
NOT_DAIRY_BUTTER = "".join(f"(?<!{x} )" for x in ("peanut", "nut", "almond", "cashew", "seed", "sunflower", "cocoa", "apple"))

# (allergen, pattern, pattern that makes the line OK, level)
RULES = [
    # gluten
    ("gluten", r"\bwheat\b|semolina|\bdurum\b|\bspelt\b|\bfarro\b|\bbarley\b|\brye\b|triticale|\bmalt|seitan|couscous|bulgur|\borzo\b|\bbeer\b|brewer'?s yeast", None, "block"),
    ("gluten", r"\bflour\b", GF + r"|\b(rice|corn|potato|tapioca|chickpea|cassava|sorghum|millet|teff|arrowroot|buckwheat)\s+flour", "block"),
    ("gluten", r"bread ?crumbs?|\bpanko\b|\bbread\b|\bbuns?\b|\brolls?\b|crackers?|croutons?|\bpita\b|\bnaan\b|\bwraps?\b|tortillas?", GF, "block"),
    ("gluten", r"soy sauce|\bshoyu\b|teriyaki|hoisin|oyster sauce|worcestershire|\bgravy\b", GF + r"|coconut aminos", "block"),
    ("gluten", r"\boats?\b|oatmeal", GF, "block"),
    ("gluten", r"\bbroth\b|\bstock\b|bouillon|seasoning (mix|packet)|taco seasoning|\bsausages?\b|\bmeatballs?\b|deli ", GF, "block"),
    # pasta / noodles: need GF and egg-free unless clearly rice-only
    ("gluten", r"\bpasta\b|spaghetti|penne|macaroni|fusilli|rotini|linguine|fettuccine|lasagna|\bnoodles?\b|ramen|udon", GF + r"|\brice (noodles?|vermicelli|sticks)|glass noodles|\bpho\b", "block"),
    ("eggs", r"\bpasta\b|spaghetti|penne|macaroni|fusilli|rotini|linguine|fettuccine|lasagna|\bnoodles?\b", EF + r"|\brice (noodles?|vermicelli|sticks)|glass noodles", "block"),
    # nuts
    ("nuts", r"almond|cashew|pecan|walnut|pistachio|hazelnut|filbert|macadamia|brazil nut|pine ?nut|pignoli|(?<!water )chestnut|peanut|groundnut|\bnuts?\b(?![- ]free)|\bnut (butter|milk|oil|flour)|marzipan|praline|nougat|gianduja|nutella|satay|frangipane", None, "block"),
    ("nuts", r"\bpesto\b|\bmole\b|curry paste", NF, "block"),
    ("nuts", r"coconut", None, "warn"),
    # eggs
    ("eggs", r"\beggs?\b|egg whites?|egg yolks?|\byolks?\b|mayonnaise|\bmayo\b|aioli|meringue|hollandaise|caesar dressing|egg wash", EF, "block"),
    # dairy
    ("dairy", PLANT + r"\bmilk\b|buttermilk|" + NOT_DAIRY_BUTTER + r"\bbutter\b(?! (beans?|lettuce))|" + PLANT + r"\bcream\b(?! of tartar)|creamer|half[- ]and[- ]half|\bghee\b|\bwhey\b|casein|custard", DF, "block"),
    ("dairy", r"chees[ey]|cheddar|mozzarella|parmesan|parmigiano|pecorino|ricotta|\bfeta\b|gouda|gruyere|\bbrie\b|provolone|mascarpone|monterey jack|pepper jack|queso|cotija|paneer|yogh?urt|\bkefir\b|creme fraiche|crème fraîche|alfredo|\branch\b", DF, "block"),
    # soy
    ("soy", r"\bsoy|tofu|tempeh|edamame|\bmiso\b|tamari|shoyu|teriyaki|hoisin|oyster sauce|worcestershire", r"soy[- ]free", "block"),
    ("soy", r"\bbroth\b|bouillon|vegetable oil|\bmayo\b|mayonnaise", r"soy[- ]free", "warn"),
    # fish and shellfish
    ("fish", r"\bfish\b|catfish|swordfish|salmon|\btuna\b|\bcod\b|tilapia|halibut|anchov|\btrout\b|sardine|mackerel|haddock|pollock|\bsnapper\b|\bmahi\b|\bbass\b|surimi|imitation crab|worcestershire|caesar dressing", r"fish[- ]free|anchovy[- ]free", "block"),
    ("shellfish", r"shellfish|shrimp|prawn|\bcrab|lobster|crayfish|crawfish|langoustine|\bscallops?\b|\bclams?\b|\bmussels?\b|\boysters?\b(?! mushroom)|squid|calamari|octopus", r"shellfish[- ]free", "block"),
    # sesame
    ("sesame", r"sesame|tahini|hummus|za'?atar|\bhalva|everything bagel", r"sesame[- ]free", "block"),
]
KNOWN = ("gluten", "nuts", "eggs", "dairy", "soy", "fish", "shellfish", "sesame")
SAFETY_TAG = {"gluten": "Gluten-Free", "nuts": "Nut-Free", "eggs": "Egg-Free", "dairy": "Dairy-Free",
              "soy": "Soy-Free", "fish": "Fish-Free", "shellfish": "Shellfish-Free", "sesame": "Sesame-Free"}


def merge(cfg):
    """Fill in defaults. Unknown settings are an error, so a typo can't silently switch off a check."""
    out = {}
    unknown = [k for k in cfg if k not in DEFAULTS]
    for section, defaults in DEFAULTS.items():
        given = cfg.get(section, {})
        unknown += [f"{section}.{k}" for k in given if k not in defaults]
        out[section] = {**defaults, **given}
    if unknown:
        raise ValueError("unknown setting(s): " + ", ".join(unknown))
    house = out["household"]
    house["avoid"] = [a.lower() for a in house["avoid"]]
    bad = [a for a in house["avoid"] if a not in KNOWN]
    if bad:
        raise ValueError(f"household.avoid has {', '.join(bad)}, but the checker only knows {', '.join(KNOWN)}. "
                         "Put other foods in household.avoid_words.")
    empty = [k for k, v in house["avoid_words"].items() if not isinstance(v, list) or not v]
    if empty:
        raise ValueError("household.avoid_words needs a list of words for: " + ", ".join(empty))
    return out


def load_config():
    try:
        return merge(json.loads(CONFIG_PATH.read_text()))
    except FileNotFoundError:
        sys.exit(f"No settings file at {CONFIG_PATH}. Copy config.example.json to config.json and edit it.")
    except ValueError as e:
        sys.exit(f"{CONFIG_PATH}: {e}")


def avoided(cfg):
    """Everything the household avoids, as names for people and prompts."""
    return cfg["household"]["avoid"] + list(cfg["household"]["avoid_words"])


def make_scanner(cfg):
    """Return scan(lines) -> [(level, allergen, line)] for lines that look unsafe for this household."""
    rules = [(a, re.compile(p, re.I), re.compile(ok, re.I) if ok else None, lvl)
             for a, p, ok, lvl in RULES if a in cfg["household"]["avoid"]]
    for name, words in cfg["household"]["avoid_words"].items():
        rules.append((name, re.compile("|".join(r"\b" + re.escape(w) for w in words), re.I), None, "block"))

    def scan(lines):
        return [(lvl, a, str(line)) for line in lines for a, pat, ok, lvl in rules
                if pat.search(str(line)) and not (ok and ok.search(str(line)))]
    return scan


def household_text(cfg):
    """The household's rules in words, for Claude."""
    h, foods = cfg["household"], avoided(cfg)
    out = ["## Household rules", "",
           f"- Avoids: {', '.join(foods)}." if foods else "- No foods to avoid.",
           f"- Servings: {h['servings']} per dinner; a double batch makes {2 * h['servings']}.",
           f"- Weeknights (Mon-Thu): {h['weeknight_minutes']} minutes or less. Fri-Sun can be longer.",
           f"- Leftover nights per week: {h['leftover_nights']}. The night before is a double batch."]
    return "\n".join(out + ["- " + n for n in h["notes"]])


if __name__ == "__main__":
    print(household_text(load_config()))
