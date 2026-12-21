"""Daymark CRM. SQLite pilot or PostgreSQL deployment."""
import customers
import channels
import conversations
import modules
import leads
import lead_flows
import logging
import outbox
import sales_docs
import billing
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager, asynccontextmanager, suppress
import asyncio, operations, workflows
from datetime import date, timedelta
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("DAYMARK_DB", ROOT / "pilot.sqlite3"))

PG = os.getenv("DAYMARK_POSTGRES")
PUBLIC_HOST = os.getenv("DAYMARK_HTTPS_HOST")
if PUBLIC_HOST and (not PG or not re.fullmatch(r"[a-z0-9.-]+", PUBLIC_HOST)):
    raise RuntimeError("An HTTPS deployment needs PostgreSQL and a single DNS hostname.")
if PG:
    import postgres

def check_idle_leads():
    with connection() as db:
        orgs = [r["id"] for r in db.execute("SELECT id FROM org WHERE suspended=0 AND industry IS NOT NULL")]
    for org in orgs:
        try:
            with connection() as db:
                if PG:
                    db.scope(org, 0)
                config = workflows.settings(db, org)
                if any(r["enabled"] and r["trigger"] == "idle" for r in config.get("flows", [])):
                    lead_flows.tick(db, workspace(db, org), time.time())
        except Exception:
            logging.exception("Workflow check failed for workspace %s", org)


async def workflow_clock():
    while True:
        try:
            await asyncio.to_thread(check_idle_leads)
        except Exception:
            logging.exception("Workflow scheduler failed")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    workers = [asyncio.create_task(workflow_clock())]
    if not PG:
        workers.append(asyncio.create_task(operations.scheduled(DB)))
    try:
        yield
    finally:
        for worker in workers:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[PUBLIC_HOST] if PUBLIC_HOST else ["localhost", "127.0.0.1", "testserver"])
templates = {
    "Marketing agency": ["Service", "Discovery", "Proposal"],
    "Software studio": ["Project type", "Scoping", "Estimate"],
    "Consulting": ["Engagement", "Consultation", "Proposal"],
    "Agriculture": ["Product", "Needs assessment", "Quotation"],
    "Automotive": ["Vehicle", "Test drive", "Negotiation"],
    "Construction": ["Project", "Site visit", "Estimate"],
    "Education": ["Program", "Application", "Admission offer"],
    "Energy & utilities": ["Solution", "Assessment", "Proposal"],
    "Events": ["Event type", "Planning", "Quotation"],
    "Financial services": ["Product", "Consultation", "Application"],
    "Fitness & wellness": ["Membership", "Trial", "Plan offered"],
    "Food & beverage": ["Order type", "Enquiry", "Quotation"],
    "Healthcare": ["Service", "Enquiry", "Booking requested"],
    "Hospitality": ["Booking type", "Availability check", "Reservation offer"],
    "Insurance": ["Policy type", "Assessment", "Quotation"],
    "Legal services": ["Practice area", "Consultation", "Engagement letter"],
    "Logistics": ["Shipment type", "Route review", "Freight quote"],
    "Manufacturing": ["Product", "Specifications", "Quotation"],
    "Nonprofit": ["Campaign", "Outreach", "Pledge"],
    "Professional services": ["Service", "Consultation", "Proposal"],
    "Real estate": ["Property type", "Viewing", "Offer"],
    "Recruitment": ["Position", "Screening", "Interview", "Offer"],
    "Retail & e-commerce": ["Product", "Enquiry", "Checkout"],
    "Technology & SaaS": ["Plan", "Discovery", "Demo", "Trial"],
    "Travel & tourism": ["Destination", "Itinerary", "Quotation"],
    "Wholesale": ["Product line", "Sample review", "Quotation"],
    "Custom business": ["Category", "Qualified", "Offer"]
}
keys = ["name","company","email","stage","amount","next","due","detail","notes","closedOn","title"]
titles = ["Name","Company","Email","Stage","Amount","Next step","Due","Detail","Notes","Close date","Deal title"]
csv_aliases = {"contact":"name","full name":"name","email address":"email","e-mail":"email",
                    "organization":"company","value":"amount","due date":"due","next":"next"}
currencies = ["USD","GBP","EUR","CAD","AUD","PKR","AED","INR"]

@contextmanager
def connection():
    if PG:
        try:
            with postgres.connect(PG) as conn:
                yield postgres.Database(conn)
        except postgres.psycopg.errors.UniqueViolation:
            raise HTTPException(409, "That entry already exists. Refresh and try again.") from None
        except (postgres.psycopg.errors.DeadlockDetected, postgres.psycopg.errors.LockNotAvailable):
            raise HTTPException(409, "Workspace busy. Please try again.") from None
        return
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()

if PG:
    postgres.verify_runtime(PG)
else:
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS org(id INTEGER PRIMARY KEY, name TEXT, template TEXT, currency TEXT, field TEXT);
        CREATE TABLE IF NOT EXISTS workspace_settings(org INTEGER PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS member(id INTEGER PRIMARY KEY, org INTEGER, name TEXT, email TEXT UNIQUE, pw TEXT, role TEXT);
        CREATE TABLE IF NOT EXISTS session(key TEXT PRIMARY KEY, member INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS recovery(member INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS invitation(key TEXT PRIMARY KEY, org INTEGER, expires INTEGER);
        CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, org INTEGER, actor TEXT, action TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

    with connection() as db:
        if "industry" not in {r["name"] for r in db.execute("PRAGMA table_info(org)")}:
            db.execute("ALTER TABLE org ADD COLUMN industry TEXT")
        customers.migrate(db)
        outbox.setup(db)
        sales_docs.setup(db)
        billing.setup(db)
        operations.setup(db)
        workflows.setup(db)
        modules.setup(db)
        leads.setup(db)
        conversations.setup(db)

def check(ok, reason, code=400):
    if not ok:
        raise HTTPException(code, reason)

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def hashed(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=salt.encode(), n=2**15, r=8, p=3, maxmem=67108864).hex()

def string(v, limit=120):
    check(isinstance(v,str) and len(v)<=limit and "\x00" not in v, f"Use text up to {limit} characters.")
    return v.strip()

def address(s):
    s = string(s,254).lower()
    check(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",s), "Enter a valid email.")
    return s

def log(db,u,action):
    db.execute("INSERT INTO log(org,actor,action) VALUES (?,?,?)",(u["org"],u["name"],action))

def limit_auth(request, action, body, session_key=None):
    # Reserve attempts in a separate transaction so failed authentication cannot undo them.
    now = int(time.time())
    address_key = str(body.get("email", ""))[:254].strip().lower()
    peer = request.client.host if request.client else "local"
    # Signed-in password checks must not consume the sign-in budget of a shared office.
    buckets = [(("confirm-ip:" if session_key else "ip:") + peer, 100)]
    if session_key:
        buckets.append(("reauth:" + session_key, 12))
    elif address_key:
        buckets.append((action + ":" + address_key, 8))
    with connection() as db:
        db.execute("DELETE FROM auth_limit WHERE expires<=?", (now,))
        for key, maximum in buckets:
            row = db.execute("""INSERT INTO auth_limit(bucket,expires,hits) VALUES(?,?,1)
                ON CONFLICT(bucket) DO UPDATE SET hits=auth_limit.hits+1 RETURNING hits""",
                (digest(key), now+60)).fetchone()
            if row["hits"] > maximum:
                raise HTTPException(429, "Too many attempts. Try again in one minute.",
                                    headers={"Retry-After":"60"})


def workspace(db, org):
    # Match SQLite's serialized writes per organization, without blocking other PG tenants.
    row = db.execute("SELECT * FROM org WHERE id=?"+(" FOR UPDATE" if PG else ""), (org,)).fetchone()
    check(row and not row["suspended"], "Workspace suspended. Contact the administrator.", 403)
    return dict(row)


def validate_password(pw):
    check(isinstance(pw,str) and 10<=len(pw)<=128,"Use a password of 10–128 characters.")


def password_matches(user, password):
    if not user or not isinstance(password,str) or not 10<=len(password)<=128:
        return False
    salt, saved = user["pw"].split(":")
    return secrets.compare_digest(hashed(password,salt),saved)


def password_record(password):
    salt = secrets.token_hex(16)
    return salt + ":" + hashed(password,salt)


def replace_password(db, user, password):
    validate_password(password)
    check(not password_matches(user,password), "Choose a different password.")
    db.execute("UPDATE member SET pw=? WHERE id=?", (password_record(password),user["id"]))
    db.execute("DELETE FROM recovery WHERE member=?", (user["id"],))
    db.execute("DELETE FROM session WHERE member=?", (user["id"],))
    reply = JSONResponse({"ok":True})
    reply.delete_cookie("daymark")
    return reply


def recover_account(db, body):
    email = address(body.get("email",""))
    code = string(body.get("code",""),100)
    user = db.execute("""SELECT m.* FROM member m JOIN recovery r ON m.id=r.member
                         WHERE m.email=? AND r.key=?""", (email,digest(code))).fetchone()
    check(user, "The email or recovery code is incorrect or the code is no longer valid.")
    workspace(db, user["org"])
    check(db.execute("SELECT 1 FROM recovery WHERE member=? AND key=?", (user["id"], digest(code))).fetchone(),
          "The recovery code is no longer valid.")
    return replace_password(db,user,body.get("password"))


def account_action(db, user, action, body, token):
    if action == "signoutOthers":
        removed = db.execute("DELETE FROM session WHERE member=? AND key<>?", (user["id"],token))
        return {"count":removed.rowcount}
    check(password_matches(user,body.get("current")), "Current password is incorrect.",403)
    if action == "changePassword":
        return replace_password(db,user,body.get("password"))
    if action == "revokeRecovery":
        db.execute("DELETE FROM recovery WHERE member=?", (user["id"],))
        return {}
    code = secrets.token_urlsafe(24)
    db.execute("INSERT INTO recovery(member,key) VALUES(?,?) ON CONFLICT(member) DO UPDATE SET key=excluded.key", (user["id"],digest(code)))
    return {"code":code}


def login(db,b,action):
    demo = action=="demo"
    if demo:
        b = dict(name="Alex Morgan", email=secrets.token_hex(12)+"@example.test",
                 password=secrets.token_urlsafe(24), org="Fieldwork Studio", template="Marketing agency")
    email = address(b.get("email",""))
    pw = b.get("password","")
    validate_password(pw)
    user = db.execute("SELECT * FROM member WHERE email=?", (email,)).fetchone()
    if action=="login":
        if not user:
            hashed(pw, "0"*32)
        check(password_matches(user,pw),"Incorrect email or password.",401)
        workspace(db, user["org"])
        check(db.execute("SELECT 1 FROM member WHERE id=? AND pw=? AND role=?",
                         (user["id"], user["pw"], user["role"])).fetchone(), "Sign in again.", 401)
        check(user["role"]!="Suspended","Access suspended. Contact your workspace owner.",403)
        uid = user["id"]
    else:
        check(not user,"This email already has an account. Sign in instead.")
        name=string(b.get("name",""))
        check(name,"Enter your name.")
        if action=="join":
            code=digest(string(b.get("code","")))
            invite=db.execute("SELECT org,role FROM invitation WHERE key=? AND expires>?",(code,time.time())).fetchone()
            check(invite,"Invalid or expired invite.")
            org=invite["org"]
            workspace(db, org)
            check(db.execute("DELETE FROM invitation WHERE key=? AND expires>?",(code,time.time())).rowcount,
                  "Invalid or expired invite.")
        else:
            label=string(b.get("org",""))
            kind=string(b.get("template",""))
            currency=string(b.get("currency","USD"))
            check(label and (not kind or kind in templates) and currency in currencies,"Check workspace settings.")
            field=setting_label(b.get("field") or templates[kind][0]) if kind else ""
            org=db.execute("INSERT INTO org(name,template,currency,field,industry) VALUES(?,?,?,?,?) RETURNING id",
                            (label,kind,currency,field,kind or None)).fetchone()["id"]
        uid=db.execute("INSERT INTO member(org,name,email,pw,role) VALUES(?,?,?,?,?) RETURNING id",
                       (org,name,email,password_record(pw),invite["role"] if action=="join" else "Owner")).fetchone()["id"]
        if demo:
            if PG:
                db.scope(org,uid)
            seed(db,org,uid)
    token=secrets.token_urlsafe(32)
    db.execute("INSERT INTO session VALUES(?,?,?)",(digest(token),uid,int(time.time())+43200))
    result=JSONResponse({"ok":True})
    result.set_cookie("daymark",token,httponly=True,secure=bool(PUBLIC_HOST),samesite="strict",max_age=43200)
    return result

def seed(db,org,uid):
    examples=[
      ("Mina Park","Northline","Proposal",8400,"Confirm scope",-2,"Brand refresh"),
      ("Sam Rivera","Orbit Goods","Discovery",5600,"Book discovery call",0,"Paid search"),
      ("Ellis Bell","Linden Works","New",3200,"Send introduction",0,"Content"),
      ("Jo Chen","Aster House","Proposal",12500,"Review proposal",2,"Launch campaign"),
      ("Sasha Reed","Morrow","Discovery",4600,"",None,"SEO"),
      ("Leon Walsh","Elm Studio","New",6800,"Send portfolio",3,"Social media"),
      ("Jules Roy","Bright Bay","Won",9900,"",None,"Brand refresh"),
      ("Ira Singh","Cedar & Co","New",2800,"Qualify lead",5,"Email marketing"),
      ("Ana Santos","Vista Labs","Won",5100,"",None,"Paid search"),
      ("Noah Klein","Harbor","Lost",3200,"",None,"SEO")]
    for i,(name,company,stage,amount,step,days,detail) in enumerate(examples):
        due=str(date.today()+timedelta(days=days)) if days is not None else ""
        d=dict(zip(keys,[name,company,name.split()[0].lower()+"@example.com",stage,amount,step,due,detail,""]))
        d.update(owner=uid if i!=4 else 0,version=1)
        if stage in ("Won","Lost"):
            d["closedOn"] = str(date.today()-timedelta(days={6:4,8:43,9:20}[i]))
        customers.insert(db,org,d,action="Sample deal")


def due_date(value):
    value = string(value, 10)
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise HTTPException(400, "Use YYYY-MM-DD for dates.")
    return value


def tasks_for(record):
    """Read old pilot records without rewriting their stored JSON."""
    if "tasks" in record:
        return record["tasks"]
    if record["next"] or record["due"]:
        return [dict(next=record["next"], due=record["due"], done=False)]
    return []


def set_tasks(record, tasks):
    check(isinstance(tasks, list) and len(tasks) <= 100, "Use up to 100 follow-ups per deal.")
    cleaned = []
    for task in tasks:
        check(isinstance(task, dict), "Invalid follow-up.")
        step = string(task.get("next", ""), 254)
        due = due_date(task.get("due", ""))
        done = task.get("done", False)
        check(type(done) is bool, "Invalid follow-up status.")
        check(step or due, "Enter a next step or a date for each follow-up.")
        check(not done or step, "Describe the follow-up before marking it done.")
        cleaned.append(dict(next=step, due=due, done=done))
    cleaned.sort(key=lambda task: (task["done"], not task["due"], task["due"]))
    record["tasks"] = cleaned
    # Keep CSV exports and contact cards on the earliest unfinished task.
    first = cleaned[0] if cleaned and not cleaned[0]["done"] else {}
    record["next"] = first.get("next", "")
    record["due"] = first.get("due", "")


def clean(b,stages,owners):
    d={k:string(b.get(k,""),2000 if k=="notes" else 254) for k in keys if k!="amount"}
    check(d["name"],"Name required.")
    d["email"]=address(d["email"])
    d["stage"]=d["stage"] or "New"
    check(d["stage"] in stages,"Unknown stage.")
    amount=str(b.get("amount") or 0).strip()
    check(re.fullmatch(r"[0-9]{1,10}(\.[0-9]{1,2})?",amount),"Use a nonnegative amount with up to two decimals.")
    d["amount"]=float(amount)
    d["due"] = due_date(d["due"])
    d["closedOn"] = due_date(d["closedOn"])
    check(d["closedOn"] <= str(date.today()), "Close date cannot be in the future.")
    d["owner"]=b.get("owner",0)
    check(type(d["owner"]) is int and d["owner"] in owners,"Invalid assignee.")
    return d

def configuration(db, cfg):
    row = db.execute("SELECT data FROM workspace_settings WHERE org=?", (cfg["id"],)).fetchone()
    if row:
        return json.loads(row["data"])
    return dict(revision=0, middle=templates[cfg["template"]][1:], fields=[])


def setting_label(value):
    label = string(value, 40)
    check(label and label.isprintable() and not label.startswith(("=", "+", "-", "@")),
          "Use a label of 1–40 characters without a leading formula symbol.")
    return label


def choose_industry(db, user, cfg, body):
    check(user["role"] == "Owner", "Only the workspace owner can choose an industry.", 403)
    check(not cfg["industry"], "Industry already selected. Reload to continue.", 409)
    kind = string(body.get("template", ""))
    check(kind in templates, "Choose an industry.")
    industry = setting_label(body.get("industry", "")) if kind == "Custom business" else kind
    # Upgraded workspaces already have a pipeline, potentially with live automations.
    if not cfg["template"]:
        db.execute("UPDATE org SET template=?, field=? WHERE id=?",
                   (kind, templates[kind][0], user["org"]))
    db.execute("UPDATE org SET industry=? WHERE id=?", (industry, user["org"]))
    modules.store(db,user["org"],dict(revision=1,modules=modules.defaults(kind, body.get("selectedModules"))))
    log(db, user, "Selected industry · " + industry)
    return {}


def save_settings(db, user, cfg, body, records):
    check(body.get("revision") == cfg["revision"], "Settings changed. Reload and try again.", 409)
    name = string(body.get("name", ""))
    currency = body.get("currency")
    check(name and currency in currencies, "Enter a business name and supported currency.")
    if currency != cfg["currency"]:
        check(not db.execute("SELECT 1 FROM lead WHERE org=? LIMIT 1",(user["org"],)).fetchone(),
              "Currency is locked while leads exist.")
        check(not records and not db.execute("SELECT 1 FROM module_item WHERE org=? LIMIT 1",
              (user["org"],)).fetchone(),"Currency is locked while deals or module records exist.")
    industry = setting_label(body.get("industry", cfg["industry"] or cfg["template"]))
    detail = setting_label(body.get("field"))
    stages, fields = body.get("middle"), body.get("fields")
    check(isinstance(stages, list) and len(stages) <= 8, "Use up to eight intermediate stages.")
    check(isinstance(fields, list) and len(fields) <= 10, "Use up to ten additional fields.")
    rename, middle = {}, []
    for entry in stages:
        check(isinstance(entry, dict), "Invalid stage.")
        label = setting_label(entry.get("label"))
        old = entry.get("original", "")
        check(isinstance(old, str) and (not old or old in cfg["middle"] and old not in rename),
              "Invalid original stage.")
        if old:
            rename[old] = label
        middle.append(label)
    check(len({s.casefold() for s in ["New", *middle, "Won", "Lost"]}) == len(middle)+3,
          "Stage names must be unique. New, Won and Lost are reserved.")

    known = {f["key"]: f for f in cfg["fields"]}
    retained, custom = set(), []
    reserved = {label.casefold() for label in titles} | set(csv_aliases)
    reserved.update({detail.casefold(), "owner", "contact name", "follow-up date"})
    for field in fields:
        check(isinstance(field, dict), "Invalid field.")
        label = setting_label(field.get("label"))
        check(label.casefold() not in reserved, "Use a different name for each contact field.")
        reserved.add(label.casefold())
        kind = field.get("type")
        check(kind in ("text", "number", "date"), "Choose text, number or date.")
        key = field.get("key", "")
        check(isinstance(key, str) and (not key or key in known and key not in retained),
              "Unknown or repeated field.")
        if key:
            check(kind == known[key]["type"], "Existing field types cannot change.")
        else:
            key = "custom_" + secrets.token_hex(8)
        retained.add(key)
        custom.append(dict(key=key, label=label, type=kind))

    removed = known.keys() - retained
    for record in records.values():
        stage = record["stage"]
        check(stage not in cfg["middle"] or stage in rename,
              "Move all deals out of a stage before removing it.")
        check(not any(record.get(k) for k in removed), "Clear field values before removing a field.")
        if stage in rename and rename[stage] != stage:
            updated = dict(record, stage=rename[stage], version=record["version"]+1)
            del updated["id"]
            db.execute("UPDATE deal SET data=? WHERE org=? AND id=?",
                       (customers.deal_json(updated), user["org"], record["id"]))
            customers.event(db,user["org"],record["contactId"],user["name"],
                            f'Stage renamed · {stage} → {rename[stage]}')

    if industry != cfg["industry"]:
        modules.change_industry(db,cfg,industry)
    workflows.rename_rules(db,user["org"],rename)
    config = dict(revision=cfg["revision"]+1, middle=middle, fields=custom)
    db.execute("UPDATE org SET name=?,currency=?,field=?,industry=? WHERE id=?", (name,currency,detail,industry,user["org"]))
    db.execute("INSERT INTO workspace_settings(org,data) VALUES(?,?) ON CONFLICT(org) DO UPDATE SET data=excluded.data",
               (user["org"],json.dumps(config)))
    log(db,user,"Updated business settings, pipeline and contact fields")
    return {}


def custom_values(body, fields, previous=None):
    previous = previous or {}
    values = {}
    for field in fields:
        key = field["key"]
        value = string(body.get(key, previous.get(key, "")), 254)
        if value and field["type"] == "date":
            value = due_date(value)
        if value and field["type"] == "number":
            check(re.fullmatch(r"-?[0-9]{1,15}(\.[0-9]{1,6})?", value),
                  f'Use a number with up to six decimal places for {field["label"]}.')
        values[key] = value
    return values


def csv_source(text, fields):
    check(isinstance(text, str) and "\x00" not in text and len(text.encode("utf-8")) <= 500000,
          "Use a UTF-8 CSV file up to 500 KB.")
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    try:
        labels = next(reader, [])
    except csv.Error:
        raise HTTPException(400, "CSV header format error.")
    check(labels and any(c.strip() for c in labels), "Include a header row.")
    check(len(labels) <= 100 and all(len(c) <= 254 for c in labels),
          "Use up to 100 columns with headers up to 254 characters.")
    aliases = dict(zip([t.lower() for t in titles], keys))
    aliases.update(csv_aliases)
    aliases.update({f["label"].lower(): f["key"] for f in fields})
    suggested = [aliases.get(c.strip().lower(), "") for c in labels]
    return reader, labels, suggested


def inspect_csv(text,stages,owners,seen,uid,mapping,fields):
    reader, labels, suggested = csv_source(text, fields)
    allowed = keys + [f["key"] for f in fields]
    cols = suggested if mapping is None else mapping
    check(isinstance(cols, list) and len(cols) == len(labels)
          and all(k == "" or k in allowed for k in cols), "Choose one mapping per CSV column.")
    rows=[]
    existing = seen.copy()
    try:
        check("name" in cols and "email" in cols,"CSV needs Name and Email columns.")
        known=[c for c in cols if c]
        check(len(known)==len(set(known)),"Use one column per field.")
        for row in reader:
            if not any(x.strip() for x in row): continue
            check(len(rows)<500,"Import up to 500 rows at once.")
            b={k:v for k,v in zip(cols,row) if k}
            item={"line":reader.line_num,"name":b.get("name",""),"email":b.get("email","")}
            try:
                check(len(row)==len(cols),"Column count mismatch.")
                d=clean(dict(b,owner=uid),stages,owners)
                d.update(custom_values(b,fields))
                check(not d["closedOn"] or d["stage"] in ("Won","Lost"),
                      "Only won or lost deals can have a close date.")
                check(d["email"] not in existing,"Email already in workspace")
                check(d["email"] not in seen,"Duplicate email in file")
                seen.add(d["email"])
                item["record"]=dict(d,version=1)
            except HTTPException as err:
                item["error"]=err.detail
                item["source"]=b
            rows.append(item)
    except csv.Error:
        raise HTTPException(400,"CSV format error.")
    check(rows,"No data rows.")
    return {"rows":rows,"ignored":[x for x,k in zip(labels,cols) if not k]}

def export_csv(records, fields):
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(titles + [f["label"] for f in fields])
    for d in records:
        extra = [d.get(f["key"], "") if f["type"] == "number" else safe(d.get(f["key"], "")) for f in fields]
        writer.writerow([safe(d[k]) for k in keys] + extra)
    return Response("\ufeff"+buf.getvalue(),media_type="text/csv")

@app.middleware("http")
async def headers(request,call_next):
    # The Meta verification handshake carries a secret in its query string.
    if request.url.path.startswith("/hooks/") and request.method=="GET":
        request.state.channel_query=request.query_params
        request.scope["query_string"]=b""
    if PUBLIC_HOST and request.url.scheme != "https":
        return JSONResponse({"detail":"HTTPS required."}, status_code=400)
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    if PUBLIC_HOST:
        response.headers["Strict-Transport-Security"]="max-age=31536000"
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'"
    return response

@app.get("/hooks/{org}/meta")
def verify_channel(org:int, request:Request):
    params=request.state.channel_query
    token=channels.config(org).get("verify","")
    check(token and params.get("hub.mode")=="subscribe" and
          secrets.compare_digest(token.encode(),params.get("hub.verify_token","").encode()),
          "Channel unavailable.",403)
    return Response(params.get("hub.challenge",""),media_type="text/plain")


def save_incoming(org, events):
    with connection() as db:
        workspace(db,org)
        if PG:
            db.scope(org,0)
        return conversations.ingest(db,org,events,string)


@app.post("/hooks/{org}/{provider}")
async def receive_message(org:int,provider:str,request:Request):
    check(provider in ("meta","sms") and 0<org<2**63,"Channel unavailable.",404)
    raw=bytearray()
    async for chunk in request.stream():
        check(len(raw)+len(chunk)<=1048576,"Message too large.",413)
        raw.extend(chunk)
    config=channels.config(org)
    if provider=="meta":
        events=channels.meta_events(config,bytes(raw),request.headers.get("X-Hub-Signature-256",""))
    else:
        events=channels.sms_events(config,bytes(raw),str(request.url),request.headers.get("X-Twilio-Signature",""))
    await asyncio.to_thread(save_incoming,org,events)
    if provider=="sms":
        return Response("<Response/>",media_type="application/xml")
    return {"ok":True}


@app.post("/api/{action}")
def api(action:str, request:Request, b:dict):
    check(request.headers.get("X-Daymark")=="1","Use the Daymark application.",403)
    if PUBLIC_HOST:
        check(request.headers.get("origin") == "https://"+PUBLIC_HOST, "Invalid origin.", 403)
        check(action != "demo", "Demo workspaces are disabled.", 403)
    if action in ("login","recover","join","start","demo"):
        limit_auth(request,action,b)
    token=digest(request.cookies.get("daymark",""))
    if action in ("changePassword","issueRecovery","revokeRecovery","workspaceAccess"):
        limit_auth(request,action,b,token)
    with connection() as db:
        db.execute("DELETE FROM session WHERE expires<=?",(time.time(),))
        if action == "recover":
            return recover_account(db,b)
        if action in ("login","start","join","demo"):
            return login(db,b,action)
        if action=="logout":
            db.execute("DELETE FROM session WHERE key=?",(token,))
            reply=JSONResponse({})
            reply.delete_cookie("daymark")
            return reply
        session_sql="SELECT m.* FROM member m JOIN session s ON s.member=m.id WHERE s.key=? AND s.expires>?"
        u=db.execute(session_sql,(token,time.time())).fetchone()
        check(u, "Sign in again.",401)
        org=u["org"]
        cfg=workspace(db,org)
        if PG:
            u=db.execute(session_sql,(token,time.time())).fetchone()
            check(u, "Sign in again.",401)
            db.scope(org,u["id"])
        check(u and u["role"]!="Suspended","Sign in again.",401)
        if action!="state":
            check(request.headers.get("X-Member")==str(u["id"]),"Session changed. Reload this page.",409)
        if action in ("changePassword","issueRecovery","revokeRecovery","signoutOthers"):
            return account_action(db,u,action,b,token)
        if action == "chooseIndustry":
            return choose_industry(db, u, cfg, b)
        if not cfg["industry"] and u["role"] == "Owner" and action == "state":
            return dict(me=u["id"], cfg=cfg, onboarding=True, industries=templates, catalog=modules.catalog())
        check(cfg["template"], "Choose an industry to finish workspace setup.", 409)
        check(u["role"]!="Viewer" or action in workflows.READ_ONLY,"Read-only workspace access.",403)
        operator=u["role"]=="Owner" and bool(db.execute("SELECT 1 FROM operator WHERE member=?",(u["id"],)).fetchone())
        if action in ("adminOverview","backupNow","workspaceAccess"):
            check(operator,"Installation administrator access required.",403)
            if action=="workspaceAccess":
                check(password_matches(u,b.get("current")), "Current password is incorrect.",403)
                operations.change_workspace(db,u,b,check,postgres=bool(PG))
            if action=="backupNow":
                check(not PG, "Use PostgreSQL backup tools on the database host.",409)
                db.commit()
                try:
                    operations.backup(DB,manual=True)
                except (OSError,sqlite3.Error,ValueError):
                    raise HTTPException(503,"Backup failed. Check disk space, database health and permissions.")
            return operations.dashboard(db,None if PG else DB)
        if action=="chatSync":
            check(u["role"]=="Owner","Owner access required.",403)
            db.commit()
            messages=channels.fetch_mail(channels.config(org))
            if not PG:
                db.execute("BEGIN IMMEDIATE")
            workspace(db,org)
            current=db.execute(session_sql,(token,time.time())).fetchone()
            check(current and current["org"]==org and current["id"]==u["id"] and current["role"]=="Owner",
                  "Session changed. Sign in again.",401)
            if PG:
                db.scope(org,u["id"])
            return dict(count=conversations.ingest(db,org,messages,string))
        if action in conversations.ACTIONS:
            return conversations.handle(db,u,action,b,string,log)
        if action in modules.ACTIONS:
            return modules.handle(db,u,cfg,action,b,setting_label,string,custom_values,log)
        if action=="changeAccess":
            return workflows.change_access(db,u,b,log)
        if action in ("mailList","saveDraft","discardDraft","downloadDraft","sendMail"):
            return outbox.handle(db,u,action,b,string)
        cfg.update(configuration(db, cfg))
        fields = cfg["fields"]
        stages=["New",*cfg["middle"],"Won","Lost"]
        if action in ("save","preview","import","columns"):
            check(request.headers.get("X-Config", str(cfg["revision"])) == str(cfg["revision"]),
                  "Workspace settings changed. Reload and try again.", 409)
        automation=workflows.settings(db,org)
        if action=="automation":
            return workflows.save_settings(db,u,b,stages,string,log)
        staff=[dict(id=x["id"],name=x["name"],role=x["role"],grants=workflows.permissions(x))
               for x in db.execute("SELECT id,name,role,grants FROM member WHERE org=?",(org,))]
        owners=[0]+[x["id"] for x in staff if x["role"] not in ("Suspended","Viewer")]
        if action=="dismissAlert":
            alerts=automation.get("alerts",{}).get(str(u["id"]),[])
            alerts[:]=[a for a in alerts if a["key"]!=b.get("key")]
            workflows.store(db,org,automation)
            return {}
        if action in leads.ACTIONS or action in lead_flows.ACTIONS:
            assignable={x["id"]:x["name"] for x in sorted(staff,key=lambda x:x["id"]) if x["id"] in owners}
            if action in lead_flows.ACTIONS:
                return lead_flows.manage(db,u,cfg,action,b,assignable,string,log)
            return leads.handle(db,u,cfg,action,b,assignable,
                                (setting_label,string,address,due_date,custom_values,log,set_tasks))
        companies={x["id"]:dict(x) for x in db.execute(
            "SELECT id,name,website,phone,notes,version FROM company WHERE org=? ORDER BY normalized",(org,))}
        if action in ("saveCompany","removeCompany"):
            log(db,u,customers.company_action(db,u,action,b,companies,string))
            return {}
        if action in ("history","interaction"):
            cid=b.get("contactId")
            check(type(cid) is int and db.execute("SELECT 1 FROM contact WHERE id=? AND org=?",
                  (cid,org)).fetchone(),"Contact unavailable.",404)
            if action=="interaction":
                note=string(b.get("note",""),2000)
                kind=b.get("kind")
                check(note and kind in ("Call","Email","Meeting","Note"),"Choose a type and enter a note.")
                customers.event(db,org,cid,u["name"],kind+" · "+note)
                log(db,u,"Logged a customer interaction")
            return {"events":[dict(x) for x in db.execute(
                "SELECT actor,description,at FROM customer_event WHERE org=? AND contact=? ORDER BY id DESC",
                (org,cid))]}
        recs=customers.records(db,org)
        for record in recs.values():
            record["tasks"] = tasks_for(record)
            record.setdefault("closedOn", "")
        if action in ("reminders","muteReminder","restoreReminders"):
            options={"item":b.get("item")} if action=="muteReminder" else {"reset":True} if action=="restoreReminders" else None
            return workflows.inbox(db,u,recs,automation,options)
        if action in billing.ACTIONS:
            return billing.handle(db,u,action,b,cfg,recs,string,due_date)
        if action in ("saveDocument","uploadDocument","documentStatus","downloadDocument","deleteDocument"):
            return sales_docs.handle(db,u,action,b,cfg,recs,string,due_date)
        if action=="state":
            logs=[dict(x) for x in db.execute("SELECT actor,action,at FROM log WHERE org=? ORDER BY id DESC LIMIT 40",(org,))]
            account = dict(operator=operator,email=u["email"],
                sessions=db.execute("SELECT COUNT(*) AS n FROM session WHERE member=?", (u["id"],)).fetchone()["n"],
                hasRecovery=bool(db.execute("SELECT 1 FROM recovery WHERE member=?", (u["id"],)).fetchone()))
            return dict(**leads.state(db,cfg),**modules.state(db,u,cfg),cfg=cfg,industries=templates if u["role"]=="Owner" else {},
                        automation=workflows.public_settings(automation,u["role"]=="Owner"),inbox=workflows.inbox(db,u,recs,automation),invoices=billing.listing(db,org) if u["role"]=="Owner" else [],documents=sales_docs.listing(db,org),companies=list(companies.values()),me=u["id"],account=account,staff=staff,stages=stages,records=list(recs.values()),logs=logs,today=str(date.today()))
        if action in ("save","remove"):
            key=b.get("id",0)
            check(type(key) is int and (key in recs or (key==0 and action=="save")),"Record unavailable.",404)
            if key:
                check(recs[key]["version"]==b.get("version"),"Record changed. Reload and try again.",409)
            if action=="save":
                cid = recs[key]["contactId"] if key else b.get("contactId")
                if not key and cid is not None:
                    check(type(cid) is int,"Invalid contact.")
                    contact = db.execute("""SELECT c.name,c.email,coalesce(co.name,'') AS company
                        FROM contact c LEFT JOIN company co ON co.id=c.company AND co.org=c.org
                        WHERE c.id=? AND c.org=?""",(cid,org)).fetchone()
                    check(contact,"Contact unavailable.",404)
                    b = dict(b, name=contact["name"],email=contact["email"],company=contact["company"])
                    check(string(b.get("title",""),254),"Enter a title for the new deal.")
                d=clean(b,stages,owners+([recs[key]["owner"]] if key else []))
                if key and "title" not in b:
                    d["title"]=recs[key]["title"]
                d.update(custom_values(b, fields, recs.get(key)))
                if d["stage"] not in ("Won", "Lost"):
                    d["closedOn"] = ""
                elif not key or recs[key]["stage"] not in ("Won", "Lost"):
                    d["closedOn"] = d["closedOn"] or str(date.today())
                elif "closedOn" not in b:
                    d["closedOn"] = recs[key]["closedOn"]
                previous = recs[key]["tasks"] if key else []
                # Old forms can echo the task list while changing just next/due.
                legacy_edit = key and b.get("tasks") == previous and any(
                    name in b and d[name] != recs[key][name] for name in ("next", "due")
                )
                if "tasks" in b and not legacy_edit:
                    tasks = b["tasks"]
                else:
                    if key:
                        for name in ("next", "due"):
                            if name not in b:
                                d[name] = recs[key][name]
                    remaining = previous[1:] if previous and not previous[0]["done"] else previous
                    tasks = tasks_for(d) + remaining
                set_tasks(d, tasks)
                workflows.schedule(d,recs.get(key),automation,set_tasks)
                if u["role"] != "Owner":
                    check(len(d["tasks"]) >= len(previous), "Only owners can remove follow-ups.", 403)
                check(not db.execute("SELECT 1 FROM contact WHERE org=? AND email=? AND id<>?",
                      (org,d["email"],cid or 0)).fetchone(),"Email already exists. Use contact history to add a deal.")
                d["version"]=recs[key]["version"]+1 if key else 1
                if key:
                    customers.update(db,u,recs[key],d,staff)
                else:
                    customers.insert(db,org,d,u["name"],cid)
                log(db,u,("Updated " if key else "Created ")+d["name"]+" · "+d["stage"])
                return {}
        grant={"invite":"invite","columns":"import","preview":"import","import":"import","export":"export"}.get(action)
        check(u["role"]=="Owner" or grant in workflows.permissions(u),"Workspace permission required.",403)
        if action=="settings":
            return save_settings(db,u,cfg,b,recs)
        if action=="remove":
            check(not db.execute("SELECT 1 FROM invoice WHERE org=? AND deal=?",(org,key)).fetchone(),
                  "Deals with invoice history must be retained.",409)
            check(not db.execute("SELECT 1 FROM sales_document WHERE org=? AND deal=?",
                  (org,key)).fetchone(),"This deal has saved documents. Keep it closed or remove drafts and files first.",409)
            check(not db.execute("SELECT 1 FROM outgoing WHERE org=? AND contact=? AND status='Sending'",
                  (org,recs[key]["contactId"])).fetchone(),"Email submission pending. Try again later.",409)
            db.execute("DELETE FROM deal WHERE org=? AND id=?",(org,key))
            cid=recs[key]["contactId"]
            if (db.execute("SELECT 1 FROM deal WHERE org=? AND contact=?",(org,cid)).fetchone()
                or db.execute("SELECT 1 FROM lead WHERE org=? AND contact=?",(org,cid)).fetchone()):
                customers.event(db,org,cid,u["name"],"Removed deal · "+(recs[key]["title"] or f"#{key}"))
            else:
                check(not b.get("keepContact"),"The other deals changed. Reload before deleting.",409)
                check(not db.execute("SELECT id FROM conversation WHERE org=? AND contact=?",(org,cid)).fetchone(),
                      "Unlink the contact in Inbox before deleting the last deal.",409)
                db.execute("DELETE FROM contact WHERE org=? AND id=?",(org,cid))
            log(db,u,"Removed deal for "+recs[key]["name"])
        elif action=="invite":
            code=secrets.token_urlsafe(18)
            role=b.get("role","Member")
            check(role in ("Member","Viewer") or (role=="Manager" and u["role"]=="Owner"),"Invalid invitation role.",403)
            db.execute("INSERT INTO invitation(key,org,expires,role,issuer) VALUES(?,?,?,?,?)",
                       (digest(code),org,int(time.time())+86400,role,u["id"]))
            log(db,u,"Generated a team invitation")
            return {"code":code}
        elif action == "columns":
            _, labels, suggested = csv_source(b.get("csv", ""), fields)
            return dict(labels=labels, suggested=suggested, fields=list(zip(keys, titles))+[(f["key"], f["label"]) for f in fields])
        elif action in ("preview","import"):
            result=inspect_csv(b.get("csv",""),stages,owners,{x["email"] for x in db.execute("SELECT email FROM contact WHERE org=?",(org,))},u["id"],b.get("mapping"),fields)
            signature=digest(json.dumps([org,u["id"],cfg["revision"],digest(b["csv"]),b.get("mapping"),result],sort_keys=True))
            if action=="preview":
                return dict(result,signature=signature)
            check(signature==b.get("signature"),"Preview changed. Preview the rows again.",409)
            valid=[x["record"] for x in result["rows"] if "record" in x]
            check(valid,"No rows ready.")
            for d in valid: customers.insert(db,org,d,u["name"],action="Imported")
            log(db,u,f"Imported {len(valid)} records")
            return {"count":len(valid)}
        elif action=="export":
            log(db,u,"Exported contacts and deals")
            return export_csv(recs.values(), fields)
        else:
            raise HTTPException(404)
        return {}

app.mount("/",StaticFiles(directory=ROOT/"web",html=True))

if __name__=="__main__":
    uvicorn.run(app, host="127.0.0.1",port=8000)
