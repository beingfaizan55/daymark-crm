"""Tenant-specific lead forms and pipelines. A contact can have many enquiries."""
from datetime import date, datetime, timedelta, timezone
import json
import re
import secrets
import time

import customers
import modules
from customers import require

ACTIONS = {"saveLeadType", "saveLead", "convertLead", "leadNote"}
SOURCES = ["Website", "Referral", "Phone", "WhatsApp", "Walk-in", "Social media", "Other"]
# Name, open pipeline stages, conversion destination and field definitions.
# An empty destination creates a deal. Other destinations use the workspace's module schema.
PRESETS = {
    "Real estate": [
        ("Buyer", "Qualified|Viewing|Offer", "", "Location", "Property type", "Budget:money",
         "Bedrooms:number", "Payment:Cash/Financing", "Down payment:money"),
        ("Seller", "Appraisal|Listing agreement", "Properties", "Address", "Property type", "Asking price:money"),
        ("Tenant", "Shortlist|Viewing|Lease review", "", "Location", "Monthly rent:money", "Move-in date:date"),
        ("Landlord", "Inspection|Listing", "Properties", "Address", "Monthly rent:money", "Available from:date"),
        ("Investor", "Consultation|Portfolio review|Offer", "", "Investment:money", "Target return:number", "Time horizon")],
    "Education": [
        ("Student admission","Counselling|Application|Offer","Admissions","Program","Qualification","Intake","Campus","Scholarship:Yes/No"),
        ("Course enquiry","Consultation|Registration","Students","Course","Start date:date","Study mode:Online/On campus")],
    "Healthcare": [
        ("Appointment request","Availability check|Confirmation","Appointments","Service","Practitioner","Appointment date:date","Time:time"),
        ("Registration","Review|Confirmation","Patients","Reference","Registration date:date")],
    "Automotive": [
        ("Vehicle buyer","Shortlist|Test drive|Negotiation","","Make and model","Budget:money","Payment:Cash/Financing","Down payment:money"),
        ("Service request","Inspection|Estimate","Service jobs","Vehicle","Service date:date","Estimate:money")],
    "Recruitment": [
        ("Candidate","Screening|Interview|Offer","Candidates","Position","Skills","Experience in years:number","Expected salary:money"),
        ("Employer","Brief|Terms","Jobs","Employer","Position","Openings:number","Closing date:date")],
    "Travel & tourism": [
        ("Traveller","Itinerary|Quotation","Bookings","Destination","Departure:date","Guests:number","Budget:money"),
        ("Group tour","Planning|Confirmation","Itineraries","Destination","Arrival:date","Departure:date","Guests:number")],
    "Software studio": [
        ("Project enquiry","Discovery|Scoping|Estimate","Projects","Requirements","Technology","Budget:money","Deadline:date"),
        ("Subscription enquiry","Demo|Trial","Subscriptions","Plan","Users:number","Monthly fee:money")],
    "Construction": [
        ("Project enquiry","Site visit|Estimate|Negotiation","Projects","Site","Plot size:number","Budget:money","Deadline:date"),
        ("Contractor enquiry","Screening|Terms","Contractors","Trade","Rate:money")],
    "Insurance": [
        ("Policy enquiry","Assessment|Quotation","Policies","Policy type","Coverage","Premium:money"),
        ("Assessment request","Review|Booking","Assessments","Assessor","Date:date")],
    "Manufacturing": [
        ("Wholesale buyer","Specifications|Quotation","Production orders","Product","Units:number","Specifications","Due date:date"),
        ("Supply offer","Sampling|Terms","Suppliers","Material","Lead time in days:number")],
    "Marketing agency": [
        ("Campaign enquiry","Discovery|Proposal","Campaigns","Channel","Budget:money","Launch date:date"),
        ("Retainer enquiry","Consultation|Negotiation","Retainers","Service","Monthly fee:money","Renewal:date")],
    "Consulting": [
        ("Advisory request","Discovery|Proposal","Engagements","Scope","Industry","Fee:money","Deadline:date"),
        ("Consultation","Review|Booking","Consultations","Topic","Date:date","Time:time")],
    "Agriculture": [
        ("Produce buyer","Availability|Quotation","Deliveries","Crop","Quantity:number","Date:date","Location"),
        ("Equipment buyer","Inspection|Quotation","","Equipment","Budget:money","Delivery date:date")],
    "Energy & utilities": [
        ("Installation request","Survey|Estimate","Installations","Site","Capacity in kW:number","Date:date","Cost:money"),
        ("Inspection request","Assessment|Booking","Inspections","Site","Inspector","Date:date")],
    "Events": [
        ("Event booking","Planning|Quotation","Events","Venue","Date:date","Guests:number","Budget:money"),
        ("Vendor proposal","Review|Negotiation","Vendors","Service","Fee:money")],
    "Financial services": [
        ("Product enquiry","Consultation|Application","Applications","Product","Amount:money","Submission date:date"),
        ("Advisory meeting","Review|Booking","Reviews","Topic","Advisor","Date:date")],
    "Fitness & wellness": [
        ("Membership enquiry","Trial|Plan offered","Memberships","Plan","Fee:money","Renewal:date"),
        ("Class booking","Availability|Reservation","Classes","Instructor","Date:date","Time:time")],
    "Food & beverage": [
        ("Table booking","Availability|Confirmation","Reservations","Guests:number","Date:date","Time:time"),
        ("Catering enquiry","Tasting|Quotation","Orders","Menu","Guests:number","Total:money","Event date:date")],
    "Hospitality": [
        ("Room booking","Availability|Offer","Reservations","Room","Arrival:date","Departure:date","Guests:number"),
        ("Group stay","Capacity check|Quotation","","Rooms:number","Arrival:date","Departure:date","Budget:money")],
    "Legal services": [
        ("Client enquiry","Consultation|Engagement","Matters","Practice area","Reference"),
        ("Hearing request","Review|Scheduling","Hearings","Court","Date:date","Time:time")],
    "Logistics": [
        ("Shipment enquiry","Route review|Freight quote","Shipments","Origin","Destination","Weight:number","Expected delivery:date"),
        ("Route contract","Planning|Offer","Routes","Origin","Destination","Distance in km:number")],
    "Nonprofit": [
        ("Donor","Outreach|Pledge","Donations","Campaign","Amount:money","Date:date"),
        ("Volunteer","Screening|Orientation","Volunteers","Skills","Hours:number","Availability")],
    "Professional services": [
        ("Service enquiry","Consultation|Proposal","Projects","Service","Deadline:date","Fee:money"),
        ("Appointment request","Review|Booking","Appointments","Service","Date:date","Time:time")],
    "Retail & e-commerce": [
        ("Product buyer","Availability|Checkout","Sales","Product","Quantity:number","Total:money","Sale date:date"),
        ("Supplier enquiry","Sample review|Terms","Suppliers","Category","Lead time in days:number")],
    "Technology & SaaS": [
        ("Demo request","Discovery|Booking","Demos","Team size:number","Presenter","Date:date","Time:time"),
        ("Trial signup","Trial|Plan review","Subscriptions","Plan","Users:number","Monthly fee:money","Renewal:date")],
    "Wholesale": [
        ("Bulk buyer","Sample review|Quotation","","Product","Quantity:number","Budget:money","Delivery date:date"),
        ("Distributor","Screening|Agreement","Distributors","Territory","Terms")],
    "Custom business": [
        ("Sales enquiry","Qualified|Proposal","","Requirements","Budget:money","Target date:date"),
        ("Service request","Review|Booking","Appointments","Service","Location","Date:date","Time:time")],
}


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS lead_config(org INTEGER PRIMARY KEY REFERENCES org(id),data TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS lead(
        id INTEGER PRIMARY KEY AUTOINCREMENT,org INTEGER NOT NULL REFERENCES org(id),
        contact INTEGER NOT NULL REFERENCES contact(id),kind TEXT NOT NULL,data TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1,created TEXT DEFAULT CURRENT_TIMESTAMP,updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE INDEX IF NOT EXISTS lead_by_org ON lead(org,kind,id)")
    db.execute("CREATE INDEX IF NOT EXISTS lead_contacts ON lead(org,contact)")


def presets(industry, enabled):
    specs=PRESETS[industry]
    result=[]
    for name,stages,target,*labels in specs:
        fields=[]
        for i,spec in enumerate(labels):
            label,_,kind=spec.partition(":")
            options=kind.split("/") if "/" in kind else []
            fields.append(dict(key=f"f{i}",label=label,type="choice" if options else kind or "text",
                options=options,required=False,points=20,match="",when="",equals=""))
            if label=="Down payment":
                fields[-1].update(when=fields[-2]["key"],equals="Financing",required=True)
        module="mod_"+target.lower().replace(" ","_")
        result.append(dict(key="type_"+secrets.token_hex(8),name=name,pipeline=name+" pipeline",
            stages=["New",*stages.split("|")],fields=fields,sources=SOURCES,threshold=20,
            route="creator",target=module if target and module in enabled else "deal",
            step="Follow up on enquiry",days=1))
    return result


def store(db,org,config):
    db.execute("""INSERT INTO lead_config(org,data) VALUES(?,?)
        ON CONFLICT(org) DO UPDATE SET data=excluded.data""",(org,json.dumps(config)))


def config_for(db,cfg):
    org=cfg["id"]
    row=db.execute("SELECT data FROM lead_config WHERE org=?",(org,)).fetchone()
    config=json.loads(row["data"]) if row else dict(revision=0,types=[],industries=[])
    label=cfg["industry"] or cfg["template"]
    industry=next((k for k in modules.CATALOG if k.casefold()==label.casefold()),"Custom business")
    if industry not in config["industries"]:
        enabled={m["key"] for m in modules.load(db,cfg)["modules"] if m["enabled"]}
        names={t["name"].casefold() for t in config["types"]}
        for t in presets(industry,enabled):
            if t["name"].casefold() not in names:
                config["types"].append(t)
        config["industries"].append(industry)
        config["revision"]+=1
        store(db,org,config)
    return config


def records(db,org):
    items=[]
    for row in db.execute("""SELECT l.id,l.kind,l.version,l.created,l.updated,l.data,
        c.id AS "contactId",c.name,c.email,c.company AS "companyId",coalesce(co.name,'') AS company
        FROM lead l JOIN contact c ON c.id=l.contact AND c.org=l.org
        LEFT JOIN company co ON co.id=c.company AND co.org=c.org
        WHERE l.org=? ORDER BY l.id DESC""",(org,)):
        item=dict(row)
        item.update(json.loads(item.pop("data")))
        items.append(item)
    return items


def score(t,values):
    return sum(f["points"] for f in t["fields"] if values.get(f["key"]) and
               (not f["match"] or values[f["key"]].casefold()==f["match"].casefold()))


def state(db,cfg):
    if not cfg["industry"]:
        return dict(leadTypes=[],leadRevision=0,leads=[])
    config=config_for(db,cfg)
    items=records(db,cfg["id"])
    types={t["key"]:t for t in config["types"]}
    for r in items:
        t=types[r["kind"]]
        if r["stage"]!="Converted":
            r["score"]=score(t,r["values"])
            r["qualified"]=r["score"]>=t["threshold"]
    return dict(leadTypes=config["types"],leadRevision=config["revision"],leads=items)


def labels(raw,label,limit=20):
    require(isinstance(raw,list) and 1<=len(raw)<=limit,f"Use 1–{limit} entries.")
    result=[label(v) for v in raw]
    require(len({v.casefold() for v in result})==len(result),"Use unique labels.")
    return result


def integer(value,limit):
    require(type(value) is int and 0<=value<=limit,f"Use a whole number between 0 and {limit}.")
    return value


def definition(b,old,types,items,staff,available,label,text):
    name=label(b.get("name"))
    pipeline=label(b.get("pipeline"))
    require(all(t is old or (t["name"].casefold()!=name.casefold() and
                t["pipeline"].casefold()!=pipeline.casefold()) for t in types),"Give each type and pipeline a unique name.")
    stages=labels(b.get("stages"),label,10)
    require(not {"converted","lost"}.intersection(s.casefold() for s in stages),"Converted and Lost are reserved.")
    sources=labels(b.get("sources"),label,30)
    route=b.get("route")
    require(route in ("creator","rotate","unassigned") or route in [str(x) for x in staff],"Choose an active assignee.")
    target=b.get("target")
    require(target=="deal" or target in available,"Choose an enabled destination.")
    specs=b.get("fields")
    require(isinstance(specs,list) and len(specs)<=20,"Use up to 20 lead fields.")
    known={f["key"]:f for f in old["fields"]} if old else {}
    fields=[]
    for spec in specs:
        require(isinstance(spec,dict),"Invalid field.")
        title=label(spec.get("label"))
        key=spec.get("key")
        kind=spec.get("type")
        require(isinstance(key,str) and re.fullmatch(r"f[a-zA-Z0-9_]{1,40}",key)
                and not any(f["key"]==key or f["label"].casefold()==title.casefold() for f in fields),
                "Use unique field names and identifiers.")
        require(kind in ("text","number","money","date","time","choice")
                and (key not in known or known[key]["type"]==kind),"Existing field types are fixed.")
        options=labels(spec.get("options"),label) if kind=="choice" else []
        when=spec.get("when","")
        equals=spec.get("equals","")
        require(isinstance(when,str) and (not when or any(f["key"]==when and equals in f["options"] for f in fields)),
                "Conditions must match an earlier choice field.")
        require(type(spec.get("required")) is bool,"Invalid field requirement.")
        match=text(spec.get("match",""),254)
        require(not options or not match or match in options,"Score a listed choice or leave the match blank.")
        fields.append(dict(key=key,label=title,type=kind,options=options,required=spec["required"],
            points=integer(spec.get("points"),100),match=match,when=when,equals=equals if when else ""))
    threshold=integer(b.get("threshold"),2000)
    require(threshold<=sum(f["points"] for f in fields),"Qualification score exceeds available points.")
    if old:
        for r in items:
            if r["kind"]!=old["key"]:
                continue
            require(r["stage"] in [*stages,"Converted","Lost"] and r["source"] in sources,
                    "A saved lead uses a removed stage or source.")
            for f in fields:
                if f["when"] and r["values"].get(f["key"]):
                    require(r["values"].get(f["when"])==f["equals"],
                            "This condition would hide a saved answer. Clear it before changing the rule.")
            for k,v in r["values"].items():
                if v:
                    require(any(f["key"]==k and (not f["options"] or v in f["options"]) for f in fields),
                            "A saved lead uses a removed field or option.")
    return dict(key=old["key"] if old else "type_"+secrets.token_hex(8),name=name,pipeline=pipeline,
                stages=stages,sources=sources,fields=fields,route=route,threshold=threshold,
                target=target,step=text(b.get("step",""),254),days=integer(b.get("days"),365))


def answers(t,raw,custom_values):
    require(isinstance(raw,dict) and set(raw)<={f["key"] for f in t["fields"]},"Unknown lead field.")
    result={}
    for f in t["fields"]:
        key=f["key"]
        if f["when"] and result.get(f["when"])!=f["equals"]:
            continue
        v=custom_values(raw,[f])[key]
        require(v or not f["required"],"Enter "+f["label"]+".")
        if v and f["type"]=="choice":
            require(v in f["options"],"Choose a listed option.")
        if v and f["type"]=="money":
            require(re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?",v),"Enter a nonnegative amount with up to two decimals.")
        if v and f["type"]=="time":
            require(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",v),"Enter a valid time.")
        result[key]=v
    return result


def assignee(selection,t,items,staff,user):
    if selection!="auto":
        require(type(selection) is int and selection in [0,*staff],"Choose an active owner.")
        return selection
    route=t["route"]
    if route=="rotate":
        last=next((r["initialOwner"] for r in items if r["kind"]==t["key"] and r["automatic"]),None)
        editors=list(staff)
        return editors[(editors.index(last)+1)%len(editors)] if last in staff else editors[0]
    if route=="unassigned":
        return 0
    if route=="creator":
        return user["id"]
    require(int(route) in staff,"Default owner unavailable. Assign manually or update the rule.")
    return int(route)


def convert(db,user,cfg,t,r,b,helpers):
    import workflows
    label,text,address,due,custom_values,log,set_tasks=helpers
    org=user["org"]
    require(r["stage"]!="Lost","Reopen this lead before converting.")
    values=answers(t,{f["key"]:r["values"].get(f["key"],"") for f in t["fields"]},custom_values)
    points=score(t,values)
    require(points>=t["threshold"],"This lead has not reached its qualification score.")
    if t["target"]=="deal":
        d=dict(title=r["title"],detail=t["name"],amount=r["amount"],owner=r["owner"],stage="New",
               notes=r["notes"],version=1,closedOn="")
        set_tasks(d,[dict(next=r["next"],due=r["due"])] if r["next"] else [])
        workflows.schedule(d,None,workflows.settings(db,org),set_tasks)
        result=customers.insert(db,org,d,user["name"],r["contactId"],action="Converted lead to deal")
    else:
        target=next((m for m in modules.load(db,cfg)["modules"] if m["key"]==t["target"]),None)
        require(target and modules.access(target,user["role"])=="edit",
                "Destination unavailable. Ask the owner to enable access or change the conversion rule.",403)
        payload=dict(module=t["target"],revision=b.get("moduleRevision"),name=r["title"],
                     status=target["stages"][0],values=b.get("destination",{}),contact=r["contactId"],notes=r["notes"])
        result=modules.handle(db,user,cfg,"saveModuleItem",payload,label,text,custom_values,log)["id"]
    return dict(target=t["target"],id=result)


def handle(db,user,cfg,action,b,staff,helpers):
    label,text,address,due,custom_values,log,set_tasks=helpers
    org=user["org"]
    require(cfg["industry"],"Complete industry setup first.",409)
    config=config_for(db,cfg)
    require(b.get("revision")==config["revision"],"Lead settings changed. Reload and try again.",409)
    types=config["types"]
    items=records(db,org)
    key=b.get("kind","")
    t=next((x for x in types if x["key"]==key),None)
    if action=="saveLeadType":
        require(user["role"]=="Owner","Only owners can change lead settings.",403)
        require(t or key=="" and len(types)<100,"Lead type unavailable.")
        available=[m["key"] for m in modules.load(db,cfg)["modules"] if m["enabled"]]
        updated=definition(b,t,types,items,staff,available,label,text)
        if t:
            types[types.index(t)]=updated
        else:
            types.append(updated)
        config["revision"]+=1
        store(db,org,config)
        log(db,user,"Updated lead type · "+updated["name"])
        return {"key":updated["key"]}
    require(t,"Unknown lead type.",404)
    lid=b.get("id",0)
    require(type(lid) is int,"Invalid lead.")
    old=next((r for r in items if r["id"]==lid and r["kind"]==key),None)
    if lid or action!="saveLead":
        require(old,"Lead unavailable.",404)
        require(b.get("version")==old["version"],"Lead changed. Refresh before editing.",409)
        require(old["stage"]!="Converted" or action=="leadNote","Already converted.",409)
    events=old["events"] if old else []
    if old:
        cid=old["contactId"]
        record={k:v for k,v in old.items() if k not in ("name","email","company","companyId","contactId",
                "id","kind","created","updated","version")}
    else:
        email=address(b.get("email",""))
        existing=db.execute("SELECT id FROM contact WHERE org=? AND email=?",(org,email)).fetchone()
        if existing:
            require(b.get("contactId")==existing["id"],"Email already exists. Select the existing contact.",409)
            cid=existing["id"]
        else:
            require(not b.get("contactId"),"Contact changed. Reload.",409)
            name=text(b.get("name",""),254)
            require(name,"Enter the contact name.")
            cid=customers.new_contact(db,org,dict(name=name,email=email,company=text(b.get("company",""),254)))
    if not old and "chatThread" in b:
        require(type(b["chatThread"]) is int, "Invalid conversation.")
        chat=db.execute("SELECT * FROM conversation WHERE org=? AND id=?",(org,b["chatThread"])).fetchone()
        require(chat and chat["version"]==b.get("chatVersion") and chat["contact"] in (None,cid),
                "Conversation changed. Check the linked contact.",409)
        require(chat["channel"]!="Email" or chat["address"]==email,"Use the conversation email.")
        db.execute("UPDATE conversation SET contact=?,version=version+1 WHERE org=? AND id=?",(cid,org,chat["id"]))
        customers.event(db,org,cid,user["name"],f'Linked conversation #{chat["id"]}')
    if action=="saveLead":
        title=text(b.get("title",""),160)
        stage=b.get("stage")
        source=b.get("source")
        priority=b.get("priority","Normal")
        require(title and stage in [*t["stages"],"Lost"] and source in t["sources"],
                "Enter a title and select a valid stage and source.")
        require(priority in ("Low","Normal","High"),"Choose a priority.")
        values=answers(t,b.get("values",{}),custom_values)
        amount=str(b.get("amount") or 0)
        require(re.fullmatch(r"[0-9]{1,10}(\.[0-9]{1,2})?",amount),"Enter an estimated value with up to two decimals.")
        selection=b.get("owner","auto")
        owner=assignee(selection,t,items,staff,user)
        step=text(b.get("next",""),254)
        deadline=due(b.get("due",""))
        if not old and t["step"] and not step and not deadline:
            step=t["step"]
            deadline=str(date.today()+timedelta(days=t["days"]))
        require(not deadline or step,"Describe the follow-up.")
        points=score(t,values)
        record=dict(title=title,stage=stage,source=source,priority=priority,amount=float(amount),
            phone=text(b.get("phone",""),40),whatsapp=text(b.get("whatsapp",""),40),
            notes=text(b.get("notes",""),2000),owner=owner,values=values,score=points,qualified=points>=t["threshold"],
            next=step,due=deadline,automatic=old["automatic"] if old else selection=="auto",
            initialOwner=old["initialOwner"] if old else owner)
        description=("Updated" if old else "Created")+" · "+stage
        if not old or old["owner"]!=owner:
            description+=" · "+(staff[owner] if owner else "Unassigned")
        if not old or (old["next"],old["due"])!=(step,deadline):
            if step:
                description+=" · "+step+(" · "+deadline if deadline else "")
        if old and old["next"] and old["next"]!=step:
            description+=" · Previous follow-up: "+old["next"]
    elif action=="leadNote":
        note=text(b.get("note",""),2000)
        medium=b.get("medium")
        require(note and medium in ("Note","Call","Email","Meeting","WhatsApp"),"Add interaction details.")
        description=medium+" · "+note
    else:
        require(not old["owner"] or old["owner"] in staff,"Reassign this lead before converting.")
        result=convert(db,user,cfg,t,old,b,helpers)
        record.update(stage="Converted",conversion=result,qualified=True,score=score(t,old["values"]))
        description="Converted · "+("Deal" if result["target"]=="deal" else "Module record")+f' #{result["id"]}'
    events.append(dict(actor=user["name"],at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),description=description))
    record["events"]=events
    record["activityAt"]=time.time()
    record.pop("timers",None)
    if old:
        db.execute("UPDATE lead SET data=?,version=version+1,updated=CURRENT_TIMESTAMP WHERE id=? AND org=?",
                   (json.dumps(record),lid,org))
    else:
        lid=db.execute("INSERT INTO lead(org,contact,kind,data) VALUES(?,?,?,?) RETURNING id",
                       (org,cid,key,json.dumps(record))).fetchone()["id"]
    import lead_flows
    lead_flows.on_save(db,org,t,lid,record,old,action,staff)
    message=f'Lead #{lid} · {record["title"]} · {description}'
    customers.event(db,org,cid,user["name"],message)
    log(db,user,f'Lead #{lid} · {record["stage"]}')
    return {"id":lid,"conversion":record.get("conversion")}
