#!/usr/bin/env python3
"""Create the Home Assistant side: helpers, phone-button automation, Alexa script, dashboard.

  ha_setup.py                               report what would be done; changes nothing
  ha_setup.py --write                       create whatever is missing
  ha_setup.py --write --update-dashboard    also replace the page layout (saves a backup file first)
  ha_setup.py --write --remove              delete everything this script creates
  ha_setup.py --export DIR                  write the same config as YAML files (needs PyYAML, no HA)
Env: HA_URL, HA_TOKEN (an administrator's token). Settings: config.json in the skill folder.
"""
import base64, json, os, pathlib, socket, ssl, struct, sys, time, urllib.error, urllib.parse, urllib.request
from common import load_config

CFG = load_config()["home_assistant"]
ALEXA, MEALIE_TODO = CFG["alexa_todo"], CFG["mealie_todo"]
URL, TOKEN = os.environ.get("HA_URL", "").rstrip("/"), os.environ.get("HA_TOKEN", "")
WRITE, REMOVE = "--write" in sys.argv, "--remove" in sys.argv

class WS:
    def __init__(self):
        u = urllib.parse.urlparse(URL)
        port = u.port or (443 if u.scheme == "https" else 80)
        s = socket.create_connection((u.hostname, port), 20)
        self.s = ssl.create_default_context().wrap_socket(s, server_hostname=u.hostname) if u.scheme == "https" else s
        self.s.sendall((f"GET /api/websocket HTTP/1.1\r\nHost: {u.hostname}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.f = self.s.makefile("rb"); assert b"101" in self.f.readline()
        while self.f.readline().strip(): pass
        self.n = 0; self.recv(); self.send({"type": "auth", "access_token": TOKEN})
        assert self.recv()["type"] == "auth_ok"
    def send(self, o):
        b = json.dumps(o).encode(); m = os.urandom(4); n = len(b)
        h = bytes([0x81, 0x80 | n]) if n < 126 else b"\x81\xfe" + struct.pack(">H", n) if n < 65536 else b"\x81\xff" + struct.pack(">Q", n)
        self.s.sendall(h + m + bytes(c ^ m[i % 4] for i, c in enumerate(b)))
    def recv(self):
        buf = b""
        while True:
            a, b = self.f.read(2); n = b & 127
            if n == 126: n = struct.unpack(">H", self.f.read(2))[0]
            elif n == 127: n = struct.unpack(">Q", self.f.read(8))[0]
            d = self.f.read(n)
            if a & 15 in (0, 1):
                buf += d
                if a & 128: return json.loads(buf)
    def call(self, **m):
        self.n += 1; self.send({"id": self.n, **m})
        while True:
            r = self.recv()
            if r.get("id") == self.n and r["type"] == "result":
                if not r["success"]: raise RuntimeError(f"{m['type']}: {r['error']}")
                return r["result"]

def rest(method, path, body=None):
    q = urllib.request.Request(URL + path, method=method, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(q, timeout=30))
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise RuntimeError(f"{path}: {e.code} {e.read()[:300]}")

HELPERS = [("input_button", "plan_meals", {"name": "Plan meals", "icon": "mdi:silverware-fork-knife"}),
    ("input_text", "meal_plan_requests", {"name": "Meal plan requests", "icon": "mdi:note-edit", "min": 0, "max": 255, "mode": "text"}),
    ("input_text", "meal_plan_decision", {"name": "Meal plan decision", "icon": "mdi:check-decagram", "min": 0, "max": 100, "mode": "text"}),
    ("input_datetime", "meal_plan_start_date", {"name": "Meal plan start date", "icon": "mdi:calendar", "has_date": True, "has_time": False}),
    ("input_boolean", "meal_plan_shopping_list", {"name": "Meal plan shopping list", "icon": "mdi:cart"})]
HELPERS += [("input_boolean", f"meal_plan_swap_{i}", {"name": f"Meal plan swap {i}", "icon": "mdi:swap-horizontal"}) for i in range(1, 8)]
AUTO_ID = "meal_plan_phone_buttons"
AUTO = {"alias": "Meal plan: phone buttons", "mode": "queued", "max": 5,
    "description": "Passes Approve / Try again / Cancel taps on the meal plan notification to the planner service.",
    "triggers": [{"trigger": "event", "event_type": "mobile_app_notification_action"}],
    "conditions": [{"condition": "template", "value_template": "{{ (trigger.event.data.action | default('', true)).startswith('MEALPLAN_') }}"}],
    "actions": [{"action": "input_text.set_value", "target": {"entity_id": "input_text.meal_plan_decision"},
                 "data": {"value": "{{ trigger.event.data.action }}"}}]}
SCRIPT_ID = "send_mealie_list_to_alexa"
SCRIPT = {"alias": "Send Mealie shopping list to Alexa", "mode": "single",
    "description": "Copies unchecked Mealie shopping items to the Alexa shopping list, skipping ones already there. One-way, add-only.",
    "sequence": [
        {"action": "todo.get_items", "target": {"entity_id": MEALIE_TODO}, "data": {"status": "needs_action"}, "response_variable": "mealie"},
        {"action": "todo.get_items", "target": {"entity_id": ALEXA}, "data": {"status": "needs_action"}, "response_variable": "alexa"},
        {"variables": {
            "existing": "{{ alexa['" + ALEXA + "']['items'] | map(attribute='summary') | map('lower') | list }}",
            "to_add": "{% set ns = namespace(out=[]) %}{% for i in mealie['" + MEALIE_TODO + "']['items'] %}{% if i.summary | lower not in existing %}"
                      "{% set ns.out = ns.out + [i.summary] %}{% endif %}{% endfor %}{{ ns.out }}"}},
        {"repeat": {"for_each": "{{ to_add }}", "sequence": [
            {"action": "todo.add_item", "continue_on_error": True, "target": {"entity_id": ALEXA}, "data": {"item": "{{ repeat.item }}"}}]}}]}
# --- dashboard (mushroom cards, button-card, card-mod glow, optional chip bar)
STATUS = "states('sensor.meal_plan_draft')"
WAITING = [{"condition": "state", "entity": "sensor.meal_plan_draft", "state": "waiting for approval"}]
def glow(rgb, when):
    return {"style": "ha-card {\n  transition: all 0.4s ease;\n  {% if " + when + " %}\n"
        f"  background: linear-gradient(135deg, rgba({rgb},0.28) 0%, rgba(22,38,74,0.65) 70%) !important;\n"
        f"  border-color: rgba({rgb},0.45) !important;\n  box-shadow: 0 0 26px rgba({rgb},0.20) !important;\n  {{% endif %}}\n}}\n"}
def head(text, icon): return {"type": "heading", "heading": text, "icon": icon, "heading_style": "title"}
def act(action, entity, **data):
    return {"action": "perform-action", "perform_action": action, "target": {"entity_id": entity}, **({"data": data} if data else {})}
def card(primary, secondary, icon, color, tap, cols=12, **more):
    return {"type": "custom:mushroom-template-card", "primary": primary, "secondary": secondary, "icon": icon, "color": color,
        "tap_action": tap, "grid_options": {"columns": cols, "rows": 1}, **more}
SWAP = [f"input_boolean.meal_plan_swap_{i}" for i in range(1, 8)]
NONE_MARKED = WAITING + [{"condition": "state", "entity": e, "state_not": "on"} for e in SWAP]
SOME_MARKED = WAITING + [{"condition": "or", "conditions": [{"condition": "state", "entity": e, "state": "on"} for e in SWAP]}]
def night(i):
    """One tappable night of the draft; tapping marks it to be swapped."""
    get = "const n = ((states['sensor.meal_plan_draft'] || {attributes: {}}).attributes.nights || [])[" + str(i) + "] || {}; const on = n.open && entity && entity.state === 'on'; "
    js = lambda body: "[[[ " + get + body + " ]]]"
    left = [{"justify-self": "start"}, {"text-align": "left"}, {"white-space": "normal"}]
    return {"type": "custom:button-card", "entity": SWAP[i], "triggers_update": ["sensor.meal_plan_draft", SWAP[i]],
        "visibility": WAITING, "grid_options": {"columns": "full"}, "show_state": False, "show_label": True,
        "icon": js("return !n.open ? 'mdi:lock' : on ? 'mdi:swap-horizontal-bold' : 'mdi:silverware-fork-knife';"),
        "name": js("return (n.day || '') + ' \u00b7 ' + (n.name || '');"),
        "label": js("return on ? 'Will be swapped. Tap to keep it.' : (n.info || '');"),
        "tap_action": {"action": js("return n.open ? 'toggle' : 'none';")}, "hold_action": {"action": "none"},
        "styles": {"grid": [{"grid-template-areas": "'i n' 'i l'"}, {"grid-template-columns": "44px 1fr"}],
            "card": [{"padding": "12px 14px"}, {"transition": "all 0.3s ease"},
                {"background": js("return on ? 'linear-gradient(135deg, rgba(255,122,107,0.28) 0%, rgba(22,38,74,0.65) 70%)' : 'var(--ha-card-background)';")},
                {"border-color": js("return on ? 'rgba(255,122,107,0.45)' : 'var(--ha-card-border-color)';")}],
            "icon": [{"width": "24px"}, {"color": js("return !n.open ? '#93a4cc' : on ? '#ff7a6b' : '#ffb547';")}],
            "name": left + [{"font-size": "14px"}, {"font-weight": "600"}],
            "label": left + [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}]}}
def btn(name, icon, color, rgb, word, cols=4, when=WAITING):
    return card(name, "", icon, color, act("input_text.set_value", "input_text.meal_plan_decision", value=f"MEALPLAN_{word}_CURRENT"),
        cols, visibility=when, card_mod=glow(rgb, "true"))
def chip(name, icon, path, here=False):
    c = {"type": "template", "icon": icon, "content": name, "icon_color": "amber" if here else "blue-grey",
         "tap_action": {"action": "navigate", "navigation_path": path}}
    if here: c["card_mod"] = {"style": "ha-card { border: 1px solid rgba(255,181,71,0.6) !important; }"}
    return c
# Four-week calendar drawn by button-card from sensor.meal_plan_calendar (published by the service)
CAL_JS = r"""[[[
  if (!entity || !entity.attributes.planned) return 'Waiting for the meal plan service\u2026';
  const a = entity.attributes, day = s => new Date(s + 'T12:00:00');
  const iso = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const mon = d => d.toLocaleDateString('en-US', {month: 'short'});
  let h = '<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;text-align:center">';
  for (const x of 'SMTWTFS') h += '<div style="font-size:12px;font-weight:600;color:var(--secondary-text-color)">' + x + '</div>';
  const d = day(a.first);
  for (let i = 0; i < 28; i++, d.setDate(d.getDate() + 1)) {
    const k = iso(d), has = k in a.planned, past = k < a.today, next = k === entity.state;
    let st = 'border-radius:12px;padding:5px 0;line-height:1.25;box-sizing:border-box;border:1px solid transparent;';
    if (has) st += 'background:rgba(255,181,71,0.22);border-color:rgba(255,181,71,0.45);';
    else if (next) st += 'border:2px dashed #4fd1c5;';
    else st += 'background:rgba(255,255,255,0.03);';
    if (past) st += 'opacity:0.35;';
    if (k === a.today) st += 'box-shadow:0 0 0 2px #5b9dff;';
    h += '<div style="' + st + '"><div style="font-size:10px;height:12px;color:var(--secondary-text-color)">' +
      (i === 0 || d.getDate() === 1 ? mon(d) : '') + '</div><div style="font-size:15px;font-weight:600">' + d.getDate() +
      '</div><div style="font-size:11px;height:14px">' + (has ? '\ud83c\udf7d\ufe0f' : '') + '</div></div>';
  }
  const n = day(entity.state).toLocaleDateString('en-US', {weekday: 'long', month: 'short', day: 'numeric'});
  return h + '</div><div style="margin-top:12px;text-align:center;font-size:14px">Next open night: <b style="color:#4fd1c5">' + n +
    '</b></div><div style="margin-top:4px;text-align:center;font-size:12px;color:var(--secondary-text-color)">\ud83c\udf7d\ufe0f planned &nbsp;\u00b7&nbsp; blue ring = today</div>';
]]]"""
CALENDAR = {"type": "custom:button-card", "entity": "sensor.meal_plan_calendar", "show_name": False, "show_icon": False, "show_state": False,
    "custom_fields": {"cal": CAL_JS}, "tap_action": {"action": "navigate", "navigation_path": "/calendar"},
    "styles": {"card": [{"padding": "14px"}], "grid": [{"grid-template-areas": "'cal'"}, {"grid-template-columns": "1fr"}],
               "custom_fields": {"cal": [{"width": "100%"}, {"white-space": "normal"}]}},
    "grid_options": {"columns": "full"}}
FOOTER = {"footer": {"max_width": 640, "card": {"type": "custom:mushroom-chips-card", "alignment": "center", "chips": [
        *[chip(c["name"], c["icon"], c["path"]) for c in CFG["nav_chips"]], chip("Meals", "mdi:silverware-fork-knife", "/meal-plan/plan", True)],
        "card_mod": {"style": "ha-card { padding: 8px; background: rgba(10,18,36,0.80); backdrop-filter: blur(14px); border-radius: 26px; border: 1px solid rgba(140,175,255,0.18); }"}}}} if CFG["nav_chips"] else {}
DASH = {"views": [{"title": "Meal plan", "path": "plan", "icon": "mdi:silverware-fork-knife", "type": "sections",
    **({"theme": CFG["theme"]} if CFG["theme"] else {}), "max_columns": 3, "dense_section_placement": True,
    "header": {"layout": "responsive", "badges_position": "bottom", "badges_wrap": "scroll", "card": {"type": "markdown", "text_only": True,
        "content": "# \U0001f37d\ufe0f Meal Plan\n{% set s = " + STATUS + " %}{{ {'waiting for approval': 'A plan is **ready for you to approve**', "
            "'working': 'Claude is planning the week\u2026', 'saving': 'Saving the plan\u2026', 'done': 'The latest plan is saved \u2705', "
            "'failed': 'The last attempt failed \u26a0\ufe0f', 'cancelled': 'The last draft was cancelled'}.get(s, 'No plan waiting') }}"}},
    **FOOTER,
    "sections": [
    {"type": "grid", "cards": [head("Plan the week", "mdi:calendar-star"),
        CALENDAR,
        card("First day", "{% set d = states('input_datetime.meal_plan_start_date') | as_datetime(none) %}{{ d.strftime('%a, %b %-d') if d else 'Next Monday' }}",
            "mdi:calendar", "blue", {"action": "more-info"}, 6, entity="input_datetime.meal_plan_start_date"),
        {"type": "tile", "entity": "input_boolean.meal_plan_shopping_list", "name": "Shopping lists", "icon": "mdi:cart", "color": "teal",
         "tap_action": {"action": "toggle"}, "icon_tap_action": {"action": "toggle"}, "grid_options": {"columns": 6, "rows": 1},
         "card_mod": glow("79,209,197", "is_state(config.entity, 'on')")},
        card("Requests (optional)", "{% set r = states('input_text.meal_plan_requests') %}{{ r if r not in ['', 'unknown', 'unavailable'] else 'Tap to add, e.g. no cooking Friday' }}",
            "mdi:note-edit", "blue-grey", {"action": "more-info"}, entity="input_text.meal_plan_requests"),
        card("Plan this week's meals", "{{ {'working': 'Planning\u2026', 'saving': 'Saving\u2026'}.get(" + STATUS + ", 'Tap to draft 7 dinners') }}",
            "mdi:silverware-fork-knife", "amber", act("input_button.press", "input_button.plan_meals"),
            vertical=True, grid_options={"columns": 12, "rows": 2},
            card_mod=glow("255,181,71", "is_state('sensor.meal_plan_draft', 'working')"))]},
    {"type": "grid", "cards": [head("This plan", "mdi:food"),
        {"type": "markdown", "text_only": True, "content": "Tap any meal you'd like to swap.", "visibility": WAITING, "grid_options": {"columns": "full"}},
        *[night(i) for i in range(7)],
        btn("Approve", "mdi:check-bold", "green", "102,187,106", "APPROVE", 4, NONE_MARKED),
        btn("Redo all", "mdi:refresh", "amber", "255,181,71", "RETRY", 4, NONE_MARKED),
        btn("Swap marked meals", "mdi:swap-horizontal-bold", "amber", "255,181,71", "SWAP", 8, SOME_MARKED),
        btn("Cancel", "mdi:close-thick", "red", "255,122,107", "CANCEL"),
        {"type": "markdown", "content": "{% set s = 'sensor.meal_plan_draft' %}{% if is_state(s, 'waiting for approval') %}"
            "{{ state_attr(s, 'extras') or 'No recipe tag fixes needed.' }}{% else %}{{ state_attr(s, 'markdown') or 'No plan yet.' }}{% endif %}",
            "grid_options": {"columns": "full"}}]},
    {"type": "grid", "cards": [head("Shopping list", "mdi:cart"),
        {"type": "markdown", "grid_options": {"columns": "full"}, "content": "{% if is_state('input_boolean.meal_plan_shopping_list', 'off') %}"
            "*Off: approving a plan won't add anything to your lists.*\n\n{% endif %}"
            "{{ state_attr('sensor.meal_plan_draft', 'shopping') or 'Items appear here with the next plan.' }}"}]}]}]}

def export(folder):
    import yaml
    out = pathlib.Path(folder); out.mkdir(parents=True, exist_ok=True)
    helpers = {}
    for d, i, cfg in HELPERS: helpers.setdefault(d, {})[i] = cfg
    for name, data in (("helpers", helpers), ("automation", [{"id": AUTO_ID, **AUTO}]), ("dashboard", DASH),
                       ("script", {SCRIPT_ID: SCRIPT} if ALEXA else None)):
        if data: (out / (name + ".yaml")).write_text(yaml.safe_dump(json.loads(json.dumps(data)), sort_keys=False, allow_unicode=True, width=1000)); print("wrote", out / (name + ".yaml"))

def main():
    if "--export" in sys.argv: return export(sys.argv[sys.argv.index("--export") + 1])
    if not URL or not TOKEN: sys.exit("Set HA_URL and HA_TOKEN.")
    ws = WS()
    have = {(d, i["id"]) for d in ("input_button", "input_text", "input_datetime", "input_boolean") for i in ws.call(type=d + "/list")}
    dash = next((d for d in ws.call(type="lovelace/dashboards/list") if d["url_path"] == "meal-plan"), None)
    auto = rest("GET", "/api/config/automation/config/" + AUTO_ID)
    print("admin:", ws.call(type="auth/current_user")["is_admin"], "| existing dashboards:", [d["url_path"] for d in ws.call(type="lovelace/dashboards/list")])
    script = rest("GET", "/api/config/script/config/" + SCRIPT_ID)
    verb = ("" if WRITE else "would ")
    if REMOVE:
        if dash: print(verb + "delete dashboard meal-plan"); WRITE and ws.call(type="lovelace/dashboards/delete", dashboard_id=dash["id"])
        if auto: print(verb + "delete automation", AUTO_ID); WRITE and rest("DELETE", "/api/config/automation/config/" + AUTO_ID)
        if script and script.get("description") == SCRIPT["description"]:
            print(verb + "delete script", SCRIPT_ID); WRITE and rest("DELETE", "/api/config/script/config/" + SCRIPT_ID)
        for d, i, _ in HELPERS:
            if (d, i) in have: print(verb + "delete", d + "." + i); WRITE and ws.call(type=d + "/delete", **{d + "_id": i})
        return
    for d, i, cfg in HELPERS:
        if (d, i) in have: print("exists", d + "." + i); continue
        if rest("GET", f"/api/states/{d}.{i}"): sys.exit(f"{d}.{i} is already used by something else")
        print(verb + "create", d + "." + i)
        if WRITE:
            r = ws.call(type=d + "/create", **cfg)
            assert r["id"] == i, r
            if i == "meal_plan_shopping_list": rest("POST", "/api/services/input_boolean/turn_on", {"entity_id": d + "." + i})
    if auto: print("exists automation", AUTO_ID)
    else: print(verb + "create automation:", AUTO["alias"]); WRITE and rest("POST", "/api/config/automation/config/" + AUTO_ID, AUTO)
    if script: print("exists script", SCRIPT_ID)
    elif ALEXA: print(verb + "create script:", SCRIPT["alias"]); WRITE and rest("POST", "/api/config/script/config/" + SCRIPT_ID, SCRIPT)
    else: print("no Alexa list in config.json, so no Alexa script")
    if dash and "--update-dashboard" in sys.argv:
        print(verb + "replace the layout of dashboard meal-plan")
        if WRITE:
            old = pathlib.Path(f"meal-plan-dashboard-backup-{int(time.time())}.json").resolve()
            old.write_text(json.dumps(ws.call(type="lovelace/config", url_path="meal-plan"), indent=1)); print("old layout saved to", old)
            ws.call(type="lovelace/config/save", url_path="meal-plan", config=DASH)
    elif dash: print("exists dashboard meal-plan")
    else:
        print(verb + "create dashboard: Meal plan (/meal-plan)")
        if WRITE:
            ws.call(type="lovelace/dashboards/create", url_path="meal-plan", title="Meal plan", icon="mdi:silverware-fork-knife", show_in_sidebar=True, require_admin=False, mode="storage")
            ws.call(type="lovelace/config/save", url_path="meal-plan", config=DASH)

if __name__ == "__main__":
    main()
