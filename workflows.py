"""Workspace permissions, stage automations and personal reminders."""
import hashlib
import conversations
import json
from datetime import date,timedelta
from customers import require

ROLES=("Manager","Member","Viewer","Suspended")
READ_ONLY={"chatList","dismissAlert","state","history","downloadDocument","reminders","muteReminder","restoreReminders"}
GRANTS={"invite","import","export"}


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS automation(org INTEGER PRIMARY KEY, settings TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS reminder_mute(
        member INTEGER NOT NULL, item TEXT NOT NULL, until_day TEXT NOT NULL, PRIMARY KEY(member,item))""")
    if "grants" not in {r["name"] for r in db.execute("PRAGMA table_info(member)")}:
        db.execute("ALTER TABLE member ADD COLUMN grants TEXT NOT NULL DEFAULT '[]'")
    if "role" not in {r["name"] for r in db.execute("PRAGMA table_info(invitation)")}:
        db.execute("ALTER TABLE invitation ADD COLUMN role TEXT NOT NULL DEFAULT 'Member'")
        db.execute("ALTER TABLE invitation ADD COLUMN issuer INTEGER")


def permissions(user):
    role=user["role"]
    if role in ("Owner","Manager"):
        return sorted(GRANTS)
    return json.loads(user["grants"]) if role=="Member" else []


def change_access(db,user,body,log):
    require(user["role"]=="Owner","Owner access required.",403)
    member=body.get("member")
    role=body.get("role")
    grants=body.get("grants",[])
    require(type(member) is int and role in ROLES,"Choose a team member and role.")
    require(isinstance(grants,list) and all(isinstance(g,str) and g in GRANTS for g in grants),
            "Unknown permission.")
    old=db.execute("SELECT * FROM member WHERE org=? AND id=?",(user["org"],member)).fetchone()
    require(old,"Member unavailable.",404)
    require(old["role"]!="Owner","Workspace owner access cannot be changed.",403)
    require(old["role"]==body.get("previous") and permissions(old)==body.get("previousGrants"),
            "Permissions changed. Reload and try again.",409)
    applied=sorted(set(grants)) if role=="Member" else []
    db.execute("UPDATE member SET role=?,grants=? WHERE org=? AND id=?",
               (role,json.dumps(applied),user["org"],member))
    db.execute("DELETE FROM session WHERE member=?",(member,))
    db.execute("DELETE FROM invitation WHERE issuer=? AND org=?",(member,user["org"]))
    log(db,user,f'Changed access for {old["name"]} · {role}'+(" · "+", ".join(applied) if applied else ""))
    return {}


def settings(db,org):
    row=db.execute("SELECT settings FROM automation WHERE org=?",(org,)).fetchone()
    return json.loads(row["settings"]) if row else dict(revision=0,lead=1,rules=[])


def store(db, org, config):
    db.execute("INSERT INTO automation VALUES(?,?) ON CONFLICT(org) DO UPDATE SET settings=excluded.settings",
               (org, json.dumps(config)))


def public_settings(config, owner):
    fields = ["revision", "lead", "rules"]
    if owner:
        fields.extend(["flows", "flowRevision", "runs"])
    return {k: config[k] for k in fields if k in config}


def save_settings(db,user,body,stages,text,log):
    require(user["role"]=="Owner","Owner access required.",403)
    old=settings(db,user["org"])
    require(body.get("revision")==old["revision"],"Automation changed. Reload and try again.",409)
    lead=body.get("lead")
    require(type(lead) is int and 0<=lead<=30,"Choose 0–30 days of notice.")
    rules=body.get("rules")
    require(isinstance(rules,list) and len(rules)<=len(stages)-2,"Use at most one rule per open stage.")
    result={}
    for rule in rules:
        require(isinstance(rule,dict),"Invalid rule.")
        stage=rule.get("stage")
        days=rule.get("days")
        step=text(rule.get("step"),254)
        require(stage in stages[:-2] and stage not in result and step,"Choose a unique open stage and next step.")
        require(type(days) is int and 0<=days<=365,"Choose 0–365 days after entering the stage.")
        result[stage]=dict(stage=stage,step=step,days=days)
    config=dict(old,revision=old["revision"]+1,lead=lead,rules=list(result.values()))
    store(db,user["org"],config)
    log(db,user,"Updated follow-up automation")
    return {}


def rename_rules(db,org,rename):
    config=settings(db,org)
    if not config["rules"]:
        return
    for rule in config["rules"]:
        stage=rule["stage"]
        if stage!="New":
            require(stage in rename,"Remove the automation rule before deleting this stage.")
            rule["stage"]=rename[stage]
    config["revision"]+=1
    db.execute("UPDATE automation SET settings=? WHERE org=?",(json.dumps(config),org))


def schedule(record,old,config,set_tasks):
    if old and old["stage"]==record["stage"]:
        return False
    rule=next((x for x in config["rules"] if x["stage"]==record["stage"]),None)
    if not rule:
        return False
    tasks=record["tasks"]
    if len(tasks)>=100 or any(not t["done"] and t["next"].casefold()==rule["step"].casefold() for t in tasks):
        return False
    due=str(date.today()+timedelta(days=rule["days"]))
    set_tasks(record,tasks+[dict(next=rule["step"],due=due)])
    return True


def inbox(db,user,records,config,body=None):
    uid=user["id"]
    today=date.today()
    through=str(today+timedelta(days=config["lead"]))
    db.execute("DELETE FROM reminder_mute WHERE member=? AND until_day<=?",(uid,str(today)))
    if body and body.get("reset"):
        db.execute("DELETE FROM reminder_mute WHERE member=?",(uid,))
    muted={r["item"] for r in db.execute("SELECT item FROM reminder_mute WHERE member=?",(uid,))}
    items=[]
    for r in records.values():
        if r["stage"] in ("Won","Lost") or not (r["owner"]==uid or (not r["owner"] and user["role"]=="Owner")):
            continue
        for index,task in enumerate(r["tasks"]):
            if task["done"] or not task["due"] or task["due"]>through:
                continue
            same=sum(1 for other in r["tasks"][:index] if other==task)
            raw=json.dumps([r["id"],task["due"],task["next"],same])
            identity=hashlib.sha256(raw.encode()).hexdigest()
            if identity not in muted:
                items.append(dict(key=identity,deal=r["id"],index=index,due=task["due"],step=task["next"],
                                  title=r["title"],name=r["name"],unassigned=not r["owner"]))
    if body is not None and not body.get("reset"):
        item=next((x for x in items if x["key"]==body.get("item")),None)
        require(item,"Reminder changed. Refresh your inbox.",409)
        until=today+timedelta(days=1)
        db.execute("INSERT INTO reminder_mute VALUES(?,?,?) ON CONFLICT(member,item) DO UPDATE SET until_day=excluded.until_day",(uid,item["key"],str(until)))
        items.remove(item)
        muted.add(item["key"])
    return dict(chats=conversations.notices(db,user,today),alerts=config.get("alerts",{}).get(str(uid),[]),items=sorted(items,key=lambda x:x["due"]),muted=len(muted),today=str(today))
