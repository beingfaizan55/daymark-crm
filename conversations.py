"""Shared conversations. Private messages in outgoing are never queried here."""
import json
import re
from datetime import date, timedelta

import channels
import customers
import outbox
from customers import require

ACTIONS = {"chatList", "chatStart", "chatUpdate", "chatLog", "chatSend", "chatTemplate",
           "chatDeleteTemplate", "chatPlan", "chatSeen"}


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS conversation (
      id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL REFERENCES org(id),
      contact INTEGER REFERENCES contact(id), channel TEXT NOT NULL, address TEXT NOT NULL,
      assigned INTEGER REFERENCES member(id), status TEXT NOT NULL DEFAULT 'Open',
      plan TEXT NOT NULL DEFAULT '[]', version INTEGER NOT NULL DEFAULT 1, updated TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(org,channel,address));
    CREATE TABLE IF NOT EXISTS chat_message (
      id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL REFERENCES org(id),
      thread INTEGER NOT NULL REFERENCES conversation(id), actor TEXT NOT NULL, kind TEXT NOT NULL,
      body TEXT NOT NULL, status TEXT NOT NULL, external TEXT, mention INTEGER REFERENCES member(id),
      at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(org,external));
    CREATE INDEX IF NOT EXISTS chat_thread ON chat_message(org,thread,id);
    CREATE TABLE IF NOT EXISTS chat_template (
      id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL REFERENCES org(id),
      name TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(org,name));
    """)


def endpoint(channel, raw, text):
    address = text(raw, 254)
    if channel == "Email":
        require(outbox.valid_mailbox(address), "Use a valid email address.")
        return address.lower()
    if channel in ("SMS", "WhatsApp", "Call"):
        address = re.sub(r"[ ()-]", "", address)
        require(re.fullmatch(r"\+[1-9][0-9]{6,14}", address), "Enter a phone number with + and country code.")
    else:
        require(channel in ("Facebook", "Instagram") and re.fullmatch(r"[0-9]{1,40}", address),
                "Use a numeric social sender ID.")
    return address


def thread(db, org, channel, address, cid=None):
    db.execute("""INSERT INTO conversation(org,channel,address,contact) VALUES(?,?,?,?)
                  ON CONFLICT(org,channel,address) DO NOTHING""", (org,channel,address,cid))
    return db.execute("SELECT * FROM conversation WHERE org=? AND channel=? AND address=?",
                      (org,channel,address)).fetchone()


def add(db, row, actor, kind, body, status, external=None, mention=None):
    org, tid = row["org"], row["id"]
    mid = db.execute("""INSERT INTO chat_message(org,thread,actor,kind,body,status,external,mention)
        VALUES(?,?,?,?,?,?,?,?) RETURNING id""", (org,tid,actor,kind,body,status,external,mention)).fetchone()["id"]
    if kind == "Incoming":
        db.execute("UPDATE conversation SET status='Open',plan='[]' WHERE org=? AND id=?", (org,tid))
    db.execute("UPDATE conversation SET updated=CURRENT_TIMESTAMP,version=version+1 WHERE org=? AND id=?", (org,tid))
    if row["contact"]:
        customers.event(db,org,row["contact"],actor,f'{row["channel"]} · {kind} · Conversation #{tid}')
    return mid


def ingest(db, org, events, text):
    count = 0
    for channel, sender, key, body in events:
        address = endpoint(channel, sender, text)
        key = text(key, 512)
        require(key, "Missing message ID.")
        external = channel + "/" + key
        if db.execute("SELECT id FROM chat_message WHERE org=? AND external=?", (org,external)).fetchone():
            continue
        contact = db.execute("SELECT id FROM contact WHERE org=? AND email=?", (org,address)).fetchone() if channel=="Email" else None
        row = thread(db,org,channel,address,contact["id"] if contact else None)
        add(db,row,address,"Incoming",text(body,10000) or "[Empty message]","Received",external)
        count += 1
    return count


def listing(db, user, selected):
    org = user["org"]
    rows = db.execute("""SELECT t.*,c.name,
        (SELECT m.body FROM chat_message m WHERE m.org=t.org AND m.thread=t.id ORDER BY m.id DESC LIMIT 1) AS preview,
        (SELECT count(*) FROM chat_message m WHERE m.org=t.org AND m.thread=t.id AND m.mention=?) AS mentions
        FROM conversation t LEFT JOIN contact c ON c.org=t.org AND c.id=t.contact
        WHERE t.org=? ORDER BY t.updated DESC,t.id DESC""",(user["id"],org))
    items = [dict(r) for r in rows]
    for item in items:
        item["plan"] = json.loads(item["plan"])
    current = next((r for r in items if r["id"] == selected), items[0] if items else None)
    messages = []
    if current:
        messages = [dict(r) for r in db.execute("""SELECT id,actor,kind,body,status,mention,at FROM chat_message
            WHERE org=? AND thread=? ORDER BY id DESC LIMIT 100""", (org,current["id"]))][::-1]
    c = channels.config(org)
    smtp = outbox.configuration(user)
    return dict(items=items, selected=current["id"] if current else 0, messages=messages,
                ready=[k for k in channels.CHANNELS if channels.ready(c,k)], sender=smtp[3] if smtp else "",
                templates=[dict(r) for r in db.execute("SELECT id,name,body FROM chat_template WHERE org=? ORDER BY name",(org,))])


def check_member(db, org, value):
    require(type(value) is int and (not value or db.execute(
        "SELECT id FROM member WHERE org=? AND id=? AND role IN ('Owner','Manager','Member')",
        (org,value)).fetchone()), "Choose an active team member.")
    return value or None


def handle(db, user, action, b, text, log):
    org = user["org"]
    tid = b.get("thread",0)
    require(type(tid) is int, "Invalid conversation.")
    if action == "chatList":
        return listing(db,user,tid)
    if action in ("chatSend","chatTemplate","chatDeleteTemplate"):
        require(user["role"]=="Owner", "Owner access required.",403)
    if action == "chatTemplate":
        name, body = text(b.get("name"),80), text(b.get("body"),1600)
        require(name and body, "Enter a template name and text.")
        result = db.execute("""INSERT INTO chat_template(org,name,body) VALUES(?,?,?)
            ON CONFLICT(org,name) DO NOTHING RETURNING id""",(org,name,body)).fetchone()
        require(result, "A template already uses this name.",409)
        log(db,user,"Added shared reply template")
        return {}
    if action == "chatDeleteTemplate":
        require(type(b.get("id")) is int,"Choose a template.")
        db.execute("DELETE FROM chat_template WHERE org=? AND id=?", (org,b["id"]))
        log(db,user,"Removed shared reply template")
        return {}
    if action in ("chatStart","chatUpdate"):
        cid = b.get("contact")
        require(type(cid) is int, "Choose a contact.")
        contact = db.execute("SELECT email FROM contact WHERE org=? AND id=?",(org,cid)).fetchone()
        require(contact or not cid, "Contact unavailable.",404)
    if action == "chatStart":
        channel = b.get("channel")
        require(channel in channels.CHANNELS,"Invalid channel.")
        address = endpoint(channel,b.get("address"),text)
        if contact and channel=="Email":
            require(contact["email"]==address,"Use this contact’s current email.")
        row = thread(db,org,channel,address,cid or None)
        require(not cid or row["contact"] in (None,cid),"Already linked to another contact.",409)
        if cid and not row["contact"]:
            db.execute("UPDATE conversation SET contact=?,version=version+1 WHERE org=? AND id=?",(cid,org,row["id"]))
        return dict(thread=row["id"])
    row = db.execute("SELECT * FROM conversation WHERE org=? AND id=?", (org,tid)).fetchone()
    require(row, "Conversation unavailable.",404)
    if action == "chatSeen":
        db.execute("UPDATE chat_message SET mention=NULL WHERE org=? AND thread=? AND mention=?", (org,tid,user["id"]))
        return {}
    require(row["version"]==b.get("version"),"Conversation changed. Refresh before continuing.",409)
    if action == "chatUpdate":
        assigned = check_member(db,org,b.get("assigned"))
        status = b.get("status")
        require(status in ("Open","Waiting","Closed"),"Choose a status.")
        if contact and row["channel"]=="Email":
            require(contact["email"]==row["address"],"The contact email does not match.")
        db.execute("""UPDATE conversation SET contact=?,assigned=?,status=?,version=version+1,
            plan=CASE WHEN ?='Closed' THEN '[]' ELSE plan END,updated=CURRENT_TIMESTAMP WHERE org=? AND id=?""",
            (cid or None,assigned,status,status,org,tid))
        log(db,user,f"Updated conversation #{tid} · {status}")
    elif action == "chatPlan":
        steps = b.get("steps")
        require(isinstance(steps,list) and len(steps)<=3 and (not steps or row["status"]!="Closed"),
                "Choose up to three steps for an open conversation.")
        plan = []
        prev = -1
        for step in steps:
            require(isinstance(step,dict),"Invalid follow-up.")
            body, days = text(step.get("body"),1600),step.get("days")
            require(body and type(days) is int and prev<days<=365,"Enter increasing days from today, from 0 to 365.")
            plan.append(dict(body=body,due=str(date.today()+timedelta(days=days))))
            prev = days
        db.execute("UPDATE conversation SET plan=?,version=version+1 WHERE org=? AND id=?",(json.dumps(plan),org,tid))
        log(db,user,f"Updated follow-ups · Conversation #{tid}")
    else:
        body = text(b.get("body"),1600)
        require(body,"Enter a message.")
        if action == "chatLog":
            kind = b.get("kind")
            require(kind in ("Internal note","Incoming","Outgoing","Call"),"Invalid entry type.")
            mention = check_member(db,org,b.get("mention",0))
            require(not mention or kind=="Internal note","Mention someone in an internal note.")
            if mention:
                name = db.execute("SELECT name FROM member WHERE org=? AND id=?", (org,mention)).fetchone()["name"]
                body = "@"+name+" · "+body
            add(db,row,user["name"],kind,body,"Logged",mention=mention)
            if b.get("complete") is True and kind in ("Outgoing","Call"):
                db.execute("UPDATE conversation SET plan=? WHERE org=? AND id=?",
                           (json.dumps(json.loads(row["plan"])[1:]),org,tid))
        elif action == "chatSend":
            return send(db,user,row,body,b,text)
    return {}


def send(db,user,row,body,b,text):
    org, tid, channel, address = row["org"],row["id"],row["channel"],row["address"]
    require(b.get("confirm") is True and b.get("recipient")==address and b.get("channel")==channel,
            "Review and confirm the recipient.")
    require(row["status"]!="Closed","Reopen the conversation first.",409)
    config = channels.config(org)
    if channel=="Email":
        smtp = outbox.configuration(user)
        require(smtp and smtp[3]==b.get("sender"),"Check the configured sender.",409)
        subject = text(b.get("subject"),200)
        require(subject and subject.isprintable(),"Enter an email subject.")
        msg = outbox.message(dict(recipient=address,subject=subject,body=body),smtp[3])
        content = subject+"\n"+body
    else:
        require(channels.ready(config,channel),"Channel unavailable.",409)
        if channel in channels.SOCIAL:
            require(db.execute("""SELECT id FROM chat_message WHERE org=? AND thread=? AND kind='Incoming'
                AND status='Received'""",(org,tid)).fetchone(),"Wait for an inbound message before replying.",409)
        content = body
    mid = add(db,row,user["name"],"Outgoing",content,"Sending")
    db.commit()
    status = outbox.submit(smtp,msg) if channel=="Email" else channels.send(config,channel,address,body)
    if hasattr(db,"scope"):
        db.scope(org,user["id"])
    else:
        db.execute("BEGIN IMMEDIATE")
    db.execute("UPDATE chat_message SET status=? WHERE org=? AND id=?", (status,org,mid))
    if status=="Accepted":
        plan = json.loads(row["plan"])
        if b.get("complete") is True:
            plan = plan[1:]
        db.execute("""UPDATE conversation SET status='Waiting',plan=?,version=version+1
            WHERE org=? AND id=? AND version=?""",(json.dumps(plan),org,tid,row["version"]+1))
    return {"status":status}


def notices(db, user, today):
    """Only the next due step and outstanding mentions need a reminder."""
    result = []
    for row in db.execute("""SELECT t.id,t.channel,t.address,t.plan,t.assigned,c.name,
        (SELECT count(*) FROM chat_message m WHERE m.org=t.org AND m.thread=t.id AND m.mention=?) AS mentions
        FROM conversation t LEFT JOIN contact c ON c.org=t.org AND c.id=t.contact WHERE t.org=?""",
        (user["id"],user["org"])):
        plan = json.loads(row["plan"])
        own = row["assigned"] == user["id"] or (not row["assigned"] and user["role"]=="Owner")
        due = own and plan and plan[0]["due"] <= str(today)
        if due or row["mentions"]:
            result.append(dict(thread=row["id"],channel=row["channel"],name=row["name"] or row["address"],
                               mentions=row["mentions"],due=plan[0]["due"] if due else ""))
    return result
