"""Workspace module definitions, role-aware records and schema validation."""
import json
import re
import secrets

from customers import require
from industry import CATALOG

ACTIONS = {"saveModule", "moveModule", "saveModuleItem", "deleteModuleItem"}
ACCESS = {"Manager": "edit", "Member": "edit", "Viewer": "view"}
RESERVED = {x.casefold() for x in ("Overview", "Leads", "Lead settings", "Contacts", "Companies", "Pipeline", "Follow-ups",
    "Reminders", "Calendar", "Reports", "Documents", "Billing", "Import", "Admin", "Team",
    "Activity", "Settings", "Account", "Modules")}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS module_config(
        org INTEGER PRIMARY KEY REFERENCES org(id), data TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS module_item(
        id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL REFERENCES org(id),
        module TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, data TEXT NOT NULL,
        updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE INDEX IF NOT EXISTS module_items ON module_item(org,module,id)")


def catalog():
    return {kind:[entry[0] for entry in entries] for kind,entries in CATALOG.items()}


def defaults(kind, selected=None):
    entries = CATALOG.get(kind, CATALOG["Custom business"])
    if selected is not None:
        require(isinstance(selected,list) and all(name in [e[0] for e in entries] for name in selected),
                "Choose modules from the selected industry.")
    result = []
    for name, stages, *labels in entries:
        fields = []
        for i, spec in enumerate(labels):
            label, _, field_type = spec.partition(":")
            fields.append(dict(key=f"f{i}", label=label, type=field_type or "text", required=False))
        result.append(dict(key="mod_"+name.lower().replace(" ","_"), name=name, fields=fields,
                           stages=stages.split("|"), access=ACCESS.copy(),
                           enabled=selected is None or name in selected))
    return result


def store(db, org, config):
    db.execute("""INSERT INTO module_config(org,data) VALUES(?,?)
        ON CONFLICT(org) DO UPDATE SET data=excluded.data""",(org,json.dumps(config)))


def load(db, cfg):
    row = db.execute("SELECT data FROM module_config WHERE org=?", (cfg["id"],)).fetchone()
    if row:
        return json.loads(row["data"])
    return dict(revision=0, modules=defaults(cfg["industry"] or cfg["template"]))


def change_industry(db, cfg, kind):
    # Keep customized definitions and records. New suggestions start disabled.
    config = load(db,cfg)
    names = {m["name"].casefold() for m in config["modules"]}
    keys = {m["key"] for m in config["modules"]}
    for module in defaults(kind, []):
        if module["key"] not in keys and module["name"].casefold() not in names:
            config["modules"].append(module)
    config["revision"] += 1
    store(db,cfg["id"],config)


def access(module, role):
    if not module["enabled"]:
        return "none"
    return "edit" if role=="Owner" else module["access"].get(role,"none")


def state(db,user,cfg):
    if not cfg["industry"]:
        return dict(moduleRevision=0,modules=[])
    role=user["role"]
    config=load(db,cfg)
    visible={}
    for module in config["modules"]:
        level=access(module,role)
        if level=="none" and role!="Owner":
            continue
        if role!="Owner":
            module.pop("access")
        visible[module["key"]]=dict(module, editable=level=="edit", items=[])
    for row in db.execute("""SELECT id,module,data,version,updated FROM module_item
                            WHERE org=? ORDER BY updated DESC,id DESC""",(user["org"],)):
        module=visible.get(row["module"])
        if module:
            module["items"].append(dict(json.loads(row["data"]),id=row["id"],
                                        version=row["version"],updated=row["updated"]))
    return dict(moduleRevision=config["revision"],modules=list(visible.values()))


def definition(db,org,body,modules,old,label):
    name=label(body.get("name"))
    require(name.casefold() not in RESERVED and all(m is old or m["name"].casefold()!=name.casefold()
            for m in modules),"Choose a unique module name.")
    stages=body.get("stages")
    require(isinstance(stages,list) and 1<=len(stages)<=12,"Use 1–12 workflow stages.")
    stages=[label(s) for s in stages]
    require(len({s.casefold() for s in stages})==len(stages),"Stage names must be unique.")
    grants=body.get("access")
    require(isinstance(grants,dict) and set(grants)==set(ACCESS) and
            all(v in ("view","edit","none") for v in grants.values()) and grants["Viewer"]!="edit",
            "Check module access. Viewers cannot edit.")
    require(type(body.get("enabled")) is bool,"Choose whether this module is enabled.")
    specs=body.get("fields")
    require(isinstance(specs,list) and len(specs)<=12,"Use up to twelve fields.")
    known={f["key"]:f for f in old["fields"]} if old else {}
    fields=[]
    labels={"name","status","contact","notes"}
    for spec in specs:
        require(isinstance(spec,dict),"Invalid field.")
        title=label(spec.get("label"))
        require(title.casefold() not in labels,"Choose a different field label.")
        labels.add(title.casefold())
        kind=spec.get("type")
        key=spec.get("key","")
        require(kind in ("text","number","money","date","time") and type(spec.get("required")) is bool,
                "Check field type and requirement.")
        require(isinstance(key,str) and (not key or key in known and known[key]["type"]==kind),
                "Existing fields must keep their type.")
        known.pop(key,None)
        fields.append(dict(key=key or "f"+secrets.token_hex(8),label=title,type=kind,required=spec["required"]))
    if old:
        for row in db.execute("SELECT data FROM module_item WHERE org=? AND module=?",(org,old["key"])):
            record=json.loads(row["data"])
            require(record["status"] in stages,"Move records before removing their stage.")
            require(not any(record["values"].get(k) for k in known),"Clear saved values before removing a field.")
    return dict(key=old["key"] if old else "mod_"+secrets.token_hex(8), name=name, fields=fields,
                enabled=body["enabled"], stages=stages, access=grants)


def handle(db,user,cfg,action,body,label,text,custom_values,log):
    org=user["org"]
    require(cfg["industry"],"The owner needs to finish setup first.",409)
    config=load(db,cfg)
    modules=config["modules"]
    key=body.get("module","")
    module=next((m for m in modules if m["key"]==key),None)
    require(body.get("revision")==config["revision"],"Modules changed. Reload before saving.",409)
    if action in ("saveModule","moveModule"):
        require(user["role"]=="Owner","Owner access required.",403)
        require(module or key=="" and action=="saveModule","Module unavailable.",404)
        if action=="moveModule":
            i=modules.index(module)
            delta=body.get("delta")
            require(type(delta) is int and delta in (-1,1) and 0<=i+delta<len(modules),"Cannot move this module.")
            modules.insert(i+delta,modules.pop(i))
        else:
            require(module or len(modules)<40,"Workspace module limit reached.")
            updated=definition(db,org,body,modules,module,label)
            if module:
                modules[modules.index(module)]=updated
            else:
                modules.append(updated)
            key=updated["key"]
        config["revision"]+=1
        store(db,org,config)
        log(db,user,"Updated workspace modules")
        return {"key":key}
    require(module and access(module,user["role"])=="edit","Module editing unavailable.",403)
    if config["revision"]==0:
        # Freeze the original preset when a legacy workspace starts using it.
        store(db,org,config)
    item=body.get("id",0)
    require(type(item) is int,"Invalid record.")
    scope=(org,key,item)
    if item or action=="deleteModuleItem":
        row=db.execute("SELECT version FROM module_item WHERE org=? AND module=? AND id=?",scope).fetchone()
        require(row,"Record unavailable.",404)
        require(row["version"]==body.get("version"),"Record changed. Refresh before editing.",409)
    if action=="deleteModuleItem":
        require(user["role"]=="Owner","Only owners may delete records.",403)
        db.execute("DELETE FROM module_item WHERE org=? AND module=? AND id=?",scope)
        log(db,user,"Deleted a module record")
        return {}
    name=text(body.get("name",""),160)
    status=body.get("status")
    contact=body.get("contact",0)
    require(name and status in module["stages"],"Enter a name and choose a workflow stage.")
    require(type(contact) is int and (contact==0 or db.execute(
        "SELECT 1 FROM contact WHERE org=? AND id=?",(org,contact)).fetchone()),"Contact unavailable.")
    values=body.get("values")
    require(isinstance(values,dict) and set(values)<={f["key"] for f in module["fields"]},"Invalid fields.")
    values=custom_values(values,module["fields"])
    for f in module["fields"]:
        value=values[f["key"]]
        require(value or not f["required"],f'Enter {f["label"]}.')
        if value and f["type"]=="money":
            require(re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?",value),"Use a non-negative amount with up to two decimals.")
        if value and f["type"]=="time":
            require(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",value),"Enter a valid time.")
    payload=json.dumps(dict(name=name,status=status,contact=contact,values=values,notes=text(body.get("notes",""),2000)))
    if item:
        db.execute("""UPDATE module_item SET data=?,version=version+1,updated=CURRENT_TIMESTAMP
                   WHERE org=? AND module=? AND id=?""",(payload,*scope))
    else:
        item=db.execute("INSERT INTO module_item(org,module,data) VALUES(?,?,?) RETURNING id",
                        (org,key,payload)).fetchone()["id"]
    log(db,user,"Updated a module record" if body.get("id") else "Created a module record")
    return {"id":item}
