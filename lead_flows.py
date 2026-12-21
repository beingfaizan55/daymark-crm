"""Lead workflows share the workspace automation row and its transaction lock."""
import json
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import HTTPException

import leads
import workflows
from customers import require

ACTIONS = {"saveFlow", "toggleFlow", "deleteFlow"}
PRIORITIES = ("Low", "Normal", "High")


def validate_conditions(raw, t, text):
    fields = {f["key"]: f for f in t["fields"]}
    choices = {"stage": t["stages"], "source": t["sources"], "priority": PRIORITIES}
    require(isinstance(raw, list) and len(raw) <= 8, "Use up to eight conditions.")
    result = []
    for c in raw:
        require(isinstance(c, dict), "Invalid condition.")
        key = text(c.get("field"), 50)
        require(key in fields or key in choices or key in ("score", "amount"), "Unknown condition field.")
        op = c.get("op")
        field = fields.get(key, {})
        numeric = key in ("score", "amount") or field.get("type") in ("number", "money")
        require(op in (("eq", "gte", "lte") if numeric else ("eq", "contains")), "Invalid comparison.")
        value = text(c.get("value"), 254)
        require(value, "Enter a comparison value.")
        if numeric:
            require(re.fullmatch(r"-?[0-9]{1,15}(\.[0-9]{1,6})?", value), "Enter a numeric comparison.")
        options = choices.get(key) or field.get("options")
        if options:
            require(op == "eq" and value in options, "Choose a listed value.")
        result.append(dict(field=key, op=op, value=value, numeric=numeric))
    return result


def validate_actions(raw, staff, text):
    require(isinstance(raw, dict) and set(raw) <= {"priority", "assign", "next", "days", "notify", "message"},
            "Invalid workflow action.")
    result = {}
    if "priority" in raw:
        require(raw["priority"] in PRIORITIES, "Choose a priority.")
        result["priority"] = raw["priority"]
    for key, options in (("assign", ["rotate", "unassigned"]), ("notify", ["owner", "assignee"])):
        if key in raw:
            require(raw[key] in options + [str(i) for i in staff], "Choose an active team member.")
            result[key] = raw[key]
    if "next" in raw:
        result["next"] = text(raw["next"], 254)
        require(result["next"], "Enter the follow-up.")
        result["days"] = leads.integer(raw.get("days"), 365)
    if "notify" in raw:
        result["message"] = text(raw.get("message"), 254)
        require(result["message"], "Enter an alert message.")
    return result


def manage(db, user, cfg, action, b, staff, text, log):
    require(user["role"] == "Owner", "Only owners can manage workflows.", 403)
    org = user["org"]
    config = workflows.settings(db, org)
    rev = config.get("flowRevision", 0)
    require(b.get("revision") == rev, "Workflows changed. Refresh and retry.", 409)
    rules = config.setdefault("flows", [])
    key = b.get("key", "")
    old = next((r for r in rules if r["key"] == key), None)
    require(old or (key == "" and action == "saveFlow"), "Workflow unavailable.", 404)
    if action == "deleteFlow":
        rules.remove(old)
        label = "Deleted"
    elif action == "toggleFlow" and old["enabled"]:
        old["enabled"] = False
        label = "Paused"
    else:
        if action == "toggleFlow":
            b = dict(old, enabled=True)
        else:
            require(b.get("leadRevision") == leads.config_for(db, cfg)["revision"], "Lead settings changed.", 409)
        t = next((t for t in leads.config_for(db, cfg)["types"] if t["key"] == b.get("kind")), None)
        require(t, "Choose a lead pipeline.")
        name = text(b.get("name"), 80)
        require(name and type(b.get("enabled")) is bool, "Enter a workflow name and status.")
        trigger = b.get("trigger")
        require(trigger in ("created", "stage", "qualified", "idle", "interaction"), "Choose a trigger.")
        minutes = leads.integer(b.get("minutes", 0), 525600)
        require(trigger != "idle" or minutes > 0, "Choose at least one minute of inactivity.")
        conditions = validate_conditions(b.get("conditions"), t, text)
        yes = validate_actions(b.get("yes"), staff, text)
        no = validate_actions(b.get("no", {}), staff, text)
        require(yes and (conditions or not no), "Add an action. An Else branch requires conditions.")
        require(b.get("match") in ("all", "any"), "Choose how to match conditions.")
        rule = dict(key=key or secrets.token_hex(12), name=name, kind=t["key"], trigger=trigger,
                    enabled=b["enabled"], minutes=minutes, conditions=conditions, match=b["match"],
                    yes=yes, no=no, since=time.time())
        if old:
            rules[rules.index(old)] = rule
        else:
            require(len(rules) < 50, "Limit of 50 workflows reached.")
            rules.append(rule)
        label = "Saved" if action == "saveFlow" else "Resumed"
    config["flowRevision"] = rev + 1
    workflows.store(db, org, config)
    log(db, user, label + " workflow · " + (b if action == "saveFlow" else old)["name"])
    return {}


def matches(c, record):
    key = c["field"]
    actual = record["values"].get(key) if key.startswith("f") else record.get(key)
    if actual in (None, ""):
        return False
    value = c["value"]
    if c["op"] == "eq" and c.get("numeric"):
        return Decimal(str(actual)) == Decimal(value)
    if c["op"] == "gte":
        return Decimal(str(actual)) >= Decimal(value)
    if c["op"] == "lte":
        return Decimal(str(actual)) <= Decimal(value)
    if c["op"] == "contains":
        return value.casefold() in str(actual).casefold()
    return str(actual).casefold() == value.casefold()


def apply(branch, rule, record, staff, owner):
    """Resolve every recipient before applying any changes in this branch."""
    changes = []
    updates = {}
    assignment = branch.get("assign")
    if assignment:
        if assignment == "rotate":
            ids = sorted(staff)
            last = rule.get("last")
            uid = ids[(ids.index(last)+1) % len(ids)] if last in ids else ids[0]
        else:
            uid = 0 if assignment == "unassigned" else int(assignment)
        require(not uid or uid in staff, "Assignee no longer available")
        updates["owner"] = uid
        changes.append("Assigned to " + staff.get(uid, "Unassigned"))
    if "priority" in branch:
        updates["priority"] = branch["priority"]
        changes.append(branch["priority"] + " priority")
    if "next" in branch:
        updates.update(next=branch["next"], due=str(date.today()+timedelta(days=branch["days"])))
        changes.append(branch["next"] + " · " + updates["due"])
    target = branch.get("notify")
    recipient = None
    if target:
        recipient = {"owner": owner, "assignee": updates.get("owner", record["owner"])}.get(target, target)
        recipient = int(recipient)
        require(recipient in staff, "No active alert recipient")
        changes.append("Alerted " + staff[recipient])
    record.update(updates)
    if assignment == "rotate":
        rule["last"] = updates["owner"]
    return " · ".join(changes), recipient


def run(db, org, config, t, lid, record, triggers, staff, now):
    if record["stage"] in ("Converted", "Lost"):
        return False
    changed = False
    for rule in config.get("flows", []):
        if not rule["enabled"] or rule["kind"] != t["key"] or rule["trigger"] not in triggers:
            continue
        if rule["trigger"] == "idle":
            start = max(rule["since"], record.get("activityAt", 0))
            if now < start + rule["minutes"]*60 or record.get("timers", {}).get(rule["key"]) == rule["since"]:
                continue
            record.setdefault("timers", {})[rule["key"]] = rule["since"]
        changed = True
        stamp = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        entry = dict(key=secrets.token_hex(12), lead=lid, name=rule["name"], at=stamp, trigger=rule["trigger"])
        try:
            validated = validate_conditions(rule["conditions"], t, lambda value, limit: value)
            checks = [matches(c, record) for c in validated]
            passed = not checks or (all(checks) if rule["match"] == "all" else any(checks))
            branch = rule["yes" if passed else "no"]
            if not branch:
                entry.update(status="Skipped", detail="Conditions did not match")
            else:
                owner = db.execute("SELECT id FROM member WHERE org=? AND role='Owner' ORDER BY id", (org,)).fetchone()
                detail, recipient = apply(branch, rule, record, staff, owner["id"] if owner else 0)
                entry.update(status="Then" if passed else "Else", detail=detail)
                if recipient:
                    alerts = config.setdefault("alerts", {}).setdefault(str(recipient), [])
                    alerts.insert(0, dict(key=entry["key"], lead=lid, at=stamp, message=branch["message"]))
                    del alerts[100:]
        except HTTPException as exc:
            entry.update(status="Failed", detail=exc.detail)
        history = config.setdefault("runs", [])
        history.insert(0, entry)
        del history[100:]
        if entry["status"] != "Skipped":
            record["events"].append(dict(actor="Workflow", at=stamp,
                description=f'{rule["name"]} · {entry["status"]} · {entry["detail"]}'))
    if changed:
        db.execute("UPDATE lead SET data=? WHERE org=? AND id=?", (json.dumps(record), org, lid))
    return changed


def on_save(db, org, t, lid, record, old, action, staff):
    triggers = set()
    if action == "leadNote":
        triggers.add("interaction")
    elif action == "saveLead":
        if not old:
            triggers.add("created")
        if old and old["stage"] != record["stage"]:
            triggers.add("stage")
        if record["qualified"] and (not old or leads.score(t, old["values"]) < t["threshold"]):
            triggers.add("qualified")
    if triggers:
        config = workflows.settings(db, org)
        if run(db, org, config, t, lid, record, triggers, staff, record["activityAt"]):
            workflows.store(db, org, config)


def tick(db, cfg, now):
    org = cfg["id"]
    config = workflows.settings(db, org)
    kinds = {r["kind"] for r in config.get("flows", []) if r["enabled"] and r["trigger"] == "idle"}
    if not kinds:
        return
    staff = {r["id"]: r["name"] for r in db.execute(
        "SELECT id,name FROM member WHERE org=? AND role IN ('Owner','Manager','Member')", (org,))}
    types = {t["key"]: t for t in leads.config_for(db, cfg)["types"]}
    changed = False
    rows = db.execute("SELECT id,kind,data FROM lead WHERE org=? ORDER BY id", (org,)).fetchall()
    for row in rows:
        if row["kind"] not in kinds:
            continue
        record = json.loads(row["data"])
        t = types[row["kind"]]
        record["score"] = leads.score(t, record["values"])
        record["qualified"] = record["score"] >= t["threshold"]
        if run(db, org, config, t, row["id"], record, {"idle"}, staff, now):
            changed = True
            db.execute("UPDATE lead SET version=version+1,updated=CURRENT_TIMESTAMP WHERE org=? AND id=?",
                       (org, row["id"]))
    if changed:
        workflows.store(db, org, config)
