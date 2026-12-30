#!/usr/bin/env python3
"""Push a week of dinners into Mealie, after checking them against the foods your household avoids.

Commands:
  export [-o library.json]                      Dump existing recipes (name, slug, tags, ingredients)
  check  week.json                              Offline allergen scan (exit 1 if flagged)
  upload week.json [--dry-run] [--allow-flagged] Create/reuse recipes, tag them, schedule dinners

Env:
  MEALIE_URL        e.g. https://mealie.home.lan
  MEALIE_TOKEN      API token (Mealie > User profile > API Tokens)
  MEALIE_CA_BUNDLE  optional path to a CA cert for a self-signed Mealie
Settings: config.json in the skill folder. Python 3.8+, standard library only.
"""
import argparse
import datetime as dt
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

from common import SAFETY_TAG, avoided, load_config, make_scanner

CFG = load_config()
TRUSTED = CFG["household"]["trust_existing_recipes"]
scan_lines = make_scanner(CFG)


def safety_tags(day):
    """Allergen-free tags, only for a recipe whose ingredients were included and passed the scan."""
    lines = ingredient_lines(day)
    if not lines:
        return []
    flagged = {a for _, a, _ in scan_lines(lines)}
    return [SAFETY_TAG[a] for a in CFG["household"]["avoid"] if a not in flagged]


def ingredient_lines(day):
    if day.get("kind") == "new":
        return day.get("recipe", {}).get("recipeIngredient", []) or []
    return day.get("recipeIngredient", []) or []


def day_label(day):
    if day.get("kind") == "new":
        return day.get("recipe", {}).get("name", "?")
    if day.get("kind") == "existing":
        return day.get("name") or day.get("slug", "?")
    return day.get("kind", "?")


def check_week(week, quiet=False):
    blocks = 0
    out = []
    days = week.get("days", [])
    # structure
    try:
        start = dt.date.fromisoformat(week["week_start"])
        expected = {(start + dt.timedelta(days=i)).isoformat() for i in range(7)}
        got = [d.get("date") for d in days]
        missing = sorted(expected - set(got))
        dupes = sorted({x for x in got if got.count(x) > 1})
        if missing:
            out.append(f"WARN  structure: no entry for {', '.join(missing)}")
        if dupes:
            out.append(f"BLOCK structure: duplicate dates {', '.join(dupes)}")
            blocks += 1
    except (KeyError, ValueError):
        out.append("BLOCK structure: week_start missing or not YYYY-MM-DD")
        blocks += 1

    for d in days:
        kind = d.get("kind")
        if kind not in ("new", "existing", "leftovers", "skip"):
            out.append(f"BLOCK {d.get('date')}: unknown kind {kind!r}")
            blocks += 1
            continue
        if kind == "new" and not d.get("recipe", {}).get("recipeIngredient"):
            out.append(f"BLOCK {d.get('date')}: new recipe has no recipeIngredient")
            blocks += 1
        if kind == "existing" and not d.get("slug"):
            out.append(f"BLOCK {d.get('date')}: existing recipe needs a slug")
            blocks += 1
        if kind == "existing" and not d.get("recipeIngredient"):
            out.append(f"WARN  {d.get('date')} {day_label(d)}: ingredients not included, so not checked")
        if kind == "leftovers" and d.get("of_date") not in {x.get("date") for x in days}:
            out.append(f"WARN  {d.get('date')}: leftovers of_date not found in the week")
        for lvl, allergen, line in scan_lines(ingredient_lines(d)):
            if kind == "existing" and TRUSTED:
                lvl = "warn"  # household.trust_existing_recipes: they know their own swaps
            tag = "BLOCK" if lvl == "block" else "WARN "
            out.append(f"{tag} {d.get('date')} {day_label(d)} [{allergen}]: {line}")
            blocks += lvl == "block"

    if not quiet:
        if not avoided(CFG):
            out.append("NOTE  config.json lists no foods to avoid, so ingredients were not checked")
        print("\n".join(out) if out else "OK: no allergen flags.")
        if blocks:
            print(f"\n{blocks} blocking issue(s). Swap the ingredient or add a qualifier "
                  "like 'certified gluten-free' / 'egg-free' / 'nut-free'.")
    return blocks


# ---------------------------------------------------------------- Mealie API
class Mealie:
    def __init__(self):
        self.base = os.environ.get("MEALIE_URL", "").rstrip("/")
        self.token = os.environ.get("MEALIE_TOKEN", "")
        if not self.base or not self.token:
            sys.exit("Set MEALIE_URL and MEALIE_TOKEN.")
        ca = os.environ.get("MEALIE_CA_BUNDLE")
        self.ctx = ssl.create_default_context(cafile=ca) if ca else None
        self._tags = None
        self._plan_path = None

    def req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method)
        r.add_header("Authorization", f"Bearer {self.token}")
        r.add_header("Accept", "application/json")
        if data is not None:
            r.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(r, context=self.ctx, timeout=60) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            e.body = e.read().decode(errors="replace")
            raise

    def all_recipes(self):
        page, items = 1, []
        while True:
            res = self.req("GET", f"/api/recipes?page={page}&perPage=100")
            items += res.get("items", [])
            if page >= res.get("total_pages", res.get("totalPages", 1)) or not res.get("items"):
                return items
            page += 1

    def recipe(self, slug):
        return self.req("GET", f"/api/recipes/{urllib.parse.quote(slug)}")

    def find_by_name(self, name):
        q = urllib.parse.quote(name)
        res = self.req("GET", f"/api/recipes?search={q}&perPage=50")
        for it in res.get("items", []):
            if it.get("name", "").strip().casefold() == name.strip().casefold():
                return it.get("slug")
        return None

    def create(self, recipe):
        res = self.req("POST", "/api/recipes/create/html-or-json",
                       {"data": json.dumps(recipe), "includeTags": False})
        return res if isinstance(res, str) else res.get("slug")

    def tag(self, name):
        if self._tags is None:
            res = self.req("GET", "/api/organizers/tags?perPage=-1")
            self._tags = {t["name"].casefold(): t for t in res.get("items", [])}
        key = name.casefold()
        if key not in self._tags:
            self._tags[key] = self.req("POST", "/api/organizers/tags", {"name": name})
        return self._tags[key]

    def add_tags(self, slug, names):
        rec = self.recipe(slug)
        have = {t["name"].casefold() for t in rec.get("tags") or []}
        new = [self.tag(n) for n in names if n.casefold() not in have]
        if new:
            tags = (rec.get("tags") or []) + [{"id": t["id"], "name": t["name"], "slug": t["slug"]} for t in new]
            self.req("PATCH", f"/api/recipes/{urllib.parse.quote(slug)}", {"tags": tags})
        return rec["id"]

    def plan(self, entry):
        paths = [self._plan_path] if self._plan_path else ["/api/households/mealplans", "/api/groups/mealplans"]
        for p in paths:
            try:
                res = self.req("POST", p, entry)
                self._plan_path = p
                return res
            except urllib.error.HTTPError as e:
                if e.code in (404, 405) and p != paths[-1]:
                    continue
                raise


def ingredient_text(i):
    if isinstance(i, str):
        return i
    return i.get("display") or i.get("originalText") or i.get("note") or ""


def cmd_export(args):
    m = Mealie()
    out = []
    for it in m.all_recipes():
        r = m.recipe(it["slug"])
        out.append({
            "name": r.get("name"),
            "slug": r.get("slug"),
            "tags": [t["name"] for t in r.get("tags") or []],
            "totalTime": r.get("totalTime"),
            "recipeIngredient": [ingredient_text(i) for i in r.get("recipeIngredient") or []],
        })
    with open(args.output, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Wrote {len(out)} recipes to {args.output}")


def cmd_check(args):
    with open(args.week) as f:
        sys.exit(1 if check_week(json.load(f)) else 0)


def cmd_upload(args):
    with open(args.week) as f:
        week = json.load(f)
    if check_week(week) and not args.allow_flagged:
        sys.exit("\nNot uploading: fix the flags above (or pass --allow-flagged).")
    days = sorted(week["days"], key=lambda d: d["date"])
    names = {}  # date -> recipe name, for leftovers titles
    for d in days:
        if d["kind"] == "new":
            names[d["date"]] = d["recipe"]["name"]
        elif d["kind"] == "existing":
            names[d["date"]] = d.get("name") or d["slug"]

    if args.dry_run:
        print("\n-- dry run, no API calls --")
        for d in days:
            k, date = d["kind"], d["date"]
            tags = safety_tags(d) + d.get("tags", [])
            if k == "new":
                print(f"{date}  create-or-reuse '{d['recipe']['name']}', tag {tags}, plan dinner")
            elif k == "existing":
                print(f"{date}  reuse '{d['slug']}', tag {tags}, plan dinner")
            elif k == "leftovers":
                print(f"{date}  note 'Leftovers: {names.get(d.get('of_date'), '?')}' (no recipe linked)")
            else:
                print(f"{date}  skip{(' - ' + d['note']) if d.get('note') else ''}")
        return

    m = Mealie()
    for d in days:
        k, date = d["kind"], d["date"]
        tags = safety_tags(d) + d.get("tags", [])
        try:
            if k in ("new", "existing"):
                if k == "existing":
                    slug, how = d["slug"], "reused"
                else:
                    slug = m.find_by_name(d["recipe"]["name"])
                    how = "reused (name match)"
                    if not slug:
                        slug, how = m.create(d["recipe"]), "created"
                rid = m.add_tags(slug, tags)
                m.plan({"date": date, "entryType": "dinner", "title": "", "text": "", "recipeId": rid})
                print(f"{date}  {how}: {slug}")
            elif k == "leftovers":
                title = f"Leftovers: {names.get(d.get('of_date'), '')}".strip()
                m.plan({"date": date, "entryType": "dinner", "title": title, "text": d.get("note", "")})
                print(f"{date}  {title}")
            elif k == "skip" and d.get("note"):
                m.plan({"date": date, "entryType": "dinner", "title": d["note"], "text": ""})
                print(f"{date}  note: {d['note']}")
        except urllib.error.HTTPError as e:
            print(f"{date}  ERROR {e.code} {e.reason}: {getattr(e, 'body', '')[:300]}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("-o", "--output", default="library.json")
    e.set_defaults(fn=cmd_export)
    c = sub.add_parser("check")
    c.add_argument("week")
    c.set_defaults(fn=cmd_check)
    u = sub.add_parser("upload")
    u.add_argument("week")
    u.add_argument("--dry-run", action="store_true")
    u.add_argument("--allow-flagged", action="store_true")
    u.set_defaults(fn=cmd_upload)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
