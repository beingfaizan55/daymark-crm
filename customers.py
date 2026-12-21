"""Workspace-scoped companies, shared contact details and deal history."""
import json
from fastapi import HTTPException


def require(ok, message, status=400):
    if not ok:
        raise HTTPException(status, message)


def company_id(db, org, name):
    if not name:
        return None
    db.execute("INSERT INTO company(org,name,normalized) VALUES(?,?,?) ON CONFLICT(org,normalized) DO NOTHING",
               (org, name, name.casefold()))
    return db.execute("SELECT id FROM company WHERE org=? AND normalized=?",
                      (org, name.casefold())).fetchone()["id"]


def event(db, org, contact, actor, description):
    db.execute("INSERT INTO customer_event(org,contact,actor,description) VALUES(?,?,?,?)",
               (org, contact, actor, description))


def profile(record):
    return {k:v for k,v in record.items() if k.startswith("custom_") and v}


def deal_json(record):
    shared = {"id","contactId","companyId","name","email","company"}
    return json.dumps({k:v for k,v in record.items() if k not in shared and not k.startswith("custom_")})


def new_contact(db, org, record):
    company = company_id(db, org, record["company"])
    return db.execute("INSERT INTO contact(org,name,email,company,fields) VALUES(?,?,?,?,?) RETURNING id",
                      (org,record["name"],record["email"],company,json.dumps(profile(record)))).fetchone()["id"]


def insert(db, org, record, actor="Daymark", contact=None, action="Created"):
    if contact is None:
        contact = new_contact(db,org,record)
    key = db.execute("INSERT INTO deal(org,contact,data) VALUES(?,?,?) RETURNING id",
                     (org,contact,deal_json(record))).fetchone()["id"]
    title = record.get("title") or f"Deal #{key}"
    event(db,org,contact,actor,f'{action} {title} · {record["stage"]} · {record["amount"]}')
    return key


def migrate(db):
    """Run once in the caller's immediate transaction, including all DDL."""
    db.execute("""CREATE TABLE IF NOT EXISTS company(
        id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL, name TEXT NOT NULL,
        normalized TEXT NOT NULL, website TEXT DEFAULT '', phone TEXT DEFAULT '',
        notes TEXT DEFAULT '', version INTEGER DEFAULT 1, UNIQUE(org,normalized))""")
    db.execute("""CREATE TABLE IF NOT EXISTS contact(
        id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL, name TEXT NOT NULL,
        email TEXT NOT NULL, company INTEGER REFERENCES company(id), fields TEXT NOT NULL,
        UNIQUE(org,email))""")
    db.execute("""CREATE TABLE IF NOT EXISTS customer_event(
        id INTEGER PRIMARY KEY, org INTEGER NOT NULL, contact INTEGER NOT NULL REFERENCES contact(id)
        ON DELETE CASCADE, actor TEXT, description TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE INDEX IF NOT EXISTS customer_history ON customer_event(org,contact,id)")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(deal)")}
    if "contact" in columns:
        return
    if columns:
        db.execute("ALTER TABLE deal RENAME TO legacy_deal")
    db.execute("""CREATE TABLE deal(id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL,
                  contact INTEGER NOT NULL REFERENCES contact(id), data TEXT NOT NULL)""")
    db.execute("CREATE INDEX deal_contact ON deal(org,contact)")
    if columns:
        for row in db.execute("SELECT * FROM legacy_deal ORDER BY id"):
            record = json.loads(row["data"])
            cid = new_contact(db,row["org"],record)
            db.execute("INSERT INTO deal(id,org,contact,data) VALUES(?,?,?,?)",
                       (row["id"],row["org"],cid,deal_json(record)))
            event(db,row["org"],cid,"Daymark",f'Existing deal #{row["id"]} linked · {record["stage"]}')
        counts = db.execute("SELECT (SELECT COUNT(*) FROM deal)=(SELECT COUNT(*) FROM legacy_deal)").fetchone()
        if not counts[0]:
            raise RuntimeError("Incomplete contact migration")
        # Never reuse an ID belonging to a deleted deal in an older browser tab.
        high = db.execute("SELECT seq FROM sqlite_sequence WHERE name='legacy_deal'").fetchone()
        if high:
            db.execute("DELETE FROM sqlite_sequence WHERE name='deal'")
            db.execute("INSERT INTO sqlite_sequence(name,seq) VALUES('deal',?)",(high[0],))
        db.execute("DROP TABLE legacy_deal")


def records(db, org):
    rows = db.execute("""SELECT d.id,d.data,c.id AS "contactId",c.name,c.email,c.fields,
                         c.company AS "companyId",COALESCE(co.name,'') AS company
                         FROM deal d JOIN contact c ON c.id=d.contact AND c.org=d.org
                         LEFT JOIN company co ON co.id=c.company AND co.org=c.org
                         WHERE d.org=? ORDER BY d.id DESC""",(org,))
    result = {}
    for row in rows:
        item = dict(row)
        item.update(json.loads(item.pop("data")))
        item.update(json.loads(item.pop("fields")))
        item.setdefault("title","")
        result[item["id"]] = item
    return result


def version_check(item, body):
    require(item and type(body.get("id")) is int,"Company unavailable.",404)
    require(item["version"] == body.get("version"),"Company changed. Reload and try again.",409)


def company_action(db, user, action, body, companies, text):
    org = user["org"]
    key = body.get("id",0)
    require(type(key) is int,"Invalid company.")
    if key or action=="removeCompany":
        version_check(companies.get(key),body)
    if action=="removeCompany":
        require(user["role"]=="Owner","Owner access required.",403)
        linked = db.execute("SELECT 1 FROM contact WHERE org=? AND company=?", (org,key)).fetchone()
        require(not linked,"Move linked contacts before removing this company.")
        db.execute("DELETE FROM company WHERE id=? AND org=?", (key,org))
        return "Removed company "+companies[key]["name"]
    name = text(body.get("name",""),254)
    require(name,"Enter a company name.")
    taken = db.execute("SELECT 1 FROM company WHERE org=? AND normalized=? AND id<>?",
                       (org,name.casefold(),key)).fetchone()
    require(not taken,"Company already exists.")
    values = (name,name.casefold(),text(body.get("website",""),254),
              text(body.get("phone",""),60),text(body.get("notes",""),2000))
    if key:
        db.execute("""UPDATE company SET name=?,normalized=?,website=?,phone=?,notes=?,version=version+1
                      WHERE id=? AND org=?""", (*values,key,org))
        old = companies[key]["name"]
        if name!=old:
            for row in db.execute("SELECT id FROM contact WHERE org=? AND company=?", (org,key)):
                bump_deals(db,org,row["id"])
                event(db,org,row["id"],user["name"],f"Company renamed · {old} → {name}")
        return "Updated company "+name
    db.execute("INSERT INTO company(name,normalized,website,phone,notes,org) VALUES(?,?,?,?,?,?)",
               (*values,org))
    return "Created company "+name


def bump_deals(db, org, contact, exclude=0):
    rows = db.execute("SELECT id,data FROM deal WHERE org=? AND contact=? AND id<>?",
                      (org,contact,exclude)).fetchall()
    for row in rows:
        deal = json.loads(row["data"])
        deal["version"] += 1
        db.execute("UPDATE deal SET data=? WHERE id=? AND org=?", (json.dumps(deal),row["id"],org))


def update(db,user,old,new,staff):
    org, cid = user["org"],old["contactId"]
    changes = []
    for key,label in (("name","Contact"),("email","Email"),("company","Company"),
                      ("title","Deal title"),("stage","Stage"),("amount","Value"),("closedOn","Close date")):
        if old[key]!=new[key]:
            changes.append(f'{label} {old[key] or "—"} → {new[key] or "—"}')
    if old["owner"]!=new["owner"]:
        names = {row["id"]:row["name"] for row in staff}
        changes.append(f'Owner {names.get(old["owner"],"Unassigned")} → {names.get(new["owner"],"Unassigned")}')
    if old["tasks"]!=new["tasks"]:
        pending = sum(not t["done"] for t in new["tasks"])
        changes.append(f'Follow-ups · {pending} pending, {len(new["tasks"])-pending} done')
        if new["next"] or new["due"]:
            changes.append(f'Next · {new["next"] or "No action"} ({new["due"] or "Undated"})')
    if old["notes"]!=new["notes"]:
        changes.append("Deal notes updated")
    if old["detail"]!=new["detail"]:
        changes.append("Deal details updated")
    if profile(old)!=profile(new):
        changes.append("Contact fields updated")
    if profile(old)!=profile(new) or any(old[k]!=new[k] for k in ("name","email","company")):
        db.execute("UPDATE contact SET name=?,email=?,company=?,fields=? WHERE id=? AND org=?",
                   (new["name"],new["email"],company_id(db,org,new["company"]),json.dumps(profile(new)),cid,org))
        bump_deals(db,org,cid,old["id"])
    db.execute("UPDATE deal SET data=? WHERE id=? AND org=?", (deal_json(new),old["id"],org))
    title = new["title"] or f'Deal #{old["id"]}'
    event(db,org,cid,user["name"],title+" · "+(" · ".join(changes) or "Saved"))
