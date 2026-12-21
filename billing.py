"""Owner-only invoice register. No card data or payment processing."""
import csv
import io
import json
from datetime import date

from fastapi.responses import Response
from customers import require
from sales_docs import clean, price, render_pdf

ACTIONS = {"issueInvoice","recordPayment","reversePayment","voidInvoice","invoicePDF","invoiceCSV"}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS invoice(
        id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL,
        deal INTEGER NOT NULL REFERENCES deal(id), source INTEGER REFERENCES sales_document(id),
        request_id TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, data TEXT NOT NULL,
        UNIQUE(org,request_id))""")
    db.execute("CREATE INDEX IF NOT EXISTS invoices_by_org ON invoice(org,deal)")


def invoice(row):
    d=json.loads(row["data"])
    paid=sum(p["cents"] for p in d["payments"] if not p.get("reversed"))
    balance=0 if d.get("void") else d["total"]-paid
    status=("Void" if d.get("void") else "Paid" if not balance else
            "Overdue" if d["due"]<date.today().isoformat() else "Partial" if paid else "Unpaid")
    return dict(d,id=row["id"],version=row["version"],deal=row["deal"],source=row["source"],
                status=status,paid=paid,balance=balance)


def listing(db,org):
    return [invoice(r) for r in db.execute("SELECT * FROM invoice WHERE org=? ORDER BY id DESC",(org,))]


def register(rows):
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(["Invoice","Customer","Company","Issued","Due","Currency","Original total","Paid","Balance","Status"])
    for d in rows:
        def safe(s):
            return "'"+s if s.lstrip().startswith(("=","+","-","@")) else s
        writer.writerow([f'INV-{d["id"]:05d}',safe(d["customer"]),safe(d["company"]),d["created"],
                         d["due"],d["currency"],price(d["total"]).replace(",",""),
                         price(d["paid"]).replace(",",""),price(d["balance"]).replace(",",""),d["status"]])
    return Response("\ufeff"+buf.getvalue(),media_type="text/csv")


def issue(db,user,b,cfg,records,text,check_date):
    org=user["org"]
    token=text(b.get("requestId"),80)
    require(len(token)>=16,"Missing invoice request ID.")
    require(not db.execute("SELECT 1 FROM invoice WHERE org=? AND request_id=?",(org,token)).fetchone(),
            "Invoice already issued. Refresh the register.",409)
    source=b.get("source")
    if source is not None:
        require(type(source) is int,"Invalid source.")
        row=db.execute("SELECT deal,status,data FROM sales_document WHERE org=? AND id=?",(org,source)).fetchone()
        require(row,"Document unavailable.",404)
        require(row["status"]=="Accepted","Only accepted documents can be invoiced.",409)
        existing=db.execute("SELECT data FROM invoice WHERE org=? AND source=?",(org,source))
        require(all(json.loads(x["data"]).get("void") for x in existing),"Document already invoiced.",409)
        deal=row["deal"]
        original=json.loads(row["data"])
        doc={k:original[k] for k in ("title","items","total","terms","scope","customer","company","email","business","currency")}
    else:
        deal=b.get("deal")
        require(type(deal) is int and deal in records,"Deal unavailable.",404)
        r=records[deal]
        doc=clean(dict(b,kind="Quotation",valid=""),text,check_date)
        doc.update(customer=r["name"],company=r["company"],email=r["email"],
                   business=cfg["name"],currency=cfg["currency"])
    issued=check_date(b.get("issued",""))
    due=check_date(b.get("due",""))
    require(issued and issued<=date.today().isoformat() and due>=issued,
            "Use an issue date through today and a due date on or after it.")
    require(doc["total"]>0,"Invoice total must be positive.")
    doc.update(kind="Invoice",created=issued,due=due,author=user["name"],payments=[])
    return db.execute("INSERT INTO invoice(org,deal,source,request_id,data) VALUES(?,?,?,?,?) RETURNING id",
                      (org,deal,source,token,json.dumps(doc))).fetchone()["id"]


def handle(db,user,action,b,cfg,records,text,check_date):
    require(user["role"]=="Owner","Owner access required.",403)
    org=user["org"]
    if action=="invoiceCSV":
        return register(listing(db,org))
    if action=="issueInvoice":
        key=issue(db,user,b,cfg,records,text,check_date)
        label="Issued"
    else:
        key=b.get("id")
        require(type(key) is int,"Invalid invoice.")
        row=db.execute("SELECT * FROM invoice WHERE org=? AND id=?",(org,key)).fetchone()
        require(row,"Invoice unavailable.",404)
        require(row["version"]==b.get("version"),"Invoice changed. Reload before continuing.",409)
        current=invoice(row)
        if action=="invoicePDF":
            return Response(render_pdf(current,key,current["status"]),media_type="application/pdf",
                            headers={"Content-Disposition":f'attachment; filename="INV-{key:05d}.pdf"'})
        d=json.loads(row["data"])
        require(not d.get("void"),"Invoice already void.",409)
        today=date.today().isoformat()
        if action=="recordPayment":
            cents=b.get("cents")
            require(type(cents) is int and 0<cents<=current["balance"],"Payment must be positive and within the balance.")
            when=check_date(b.get("date",""))
            require(d["created"]<=when<=today,"Use a payment date between issue and today.")
            method=b.get("method")
            require(method in ("Bank transfer","Cash","Check","Other"),"Select a payment method.")
            d["payments"].append(dict(cents=cents,date=when,method=method,reference=text(b.get("reference",""),100),
                                      actor=user["name"]))
            label="Recorded payment on"
        else:
            reason=text(b.get("reason",""),200)
            require(reason,"Provide a reason for the correction.")
            if action=="reversePayment":
                index=b.get("index")
                require(type(index) is int and 0<=index<len(d["payments"]),"Payment unavailable.",404)
                payment=d["payments"][index]
                require(not payment.get("reversed"),"Payment already reversed.",409)
                payment.update(reversed=today,reason=reason,reversedBy=user["name"])
                label="Reversed payment on"
            else:
                require(action=="voidInvoice" and not current["paid"],"Reverse recorded payments before voiding.",409)
                d.update(void=today,reason=reason,voidBy=user["name"])
                label="Voided"
        db.execute("UPDATE invoice SET data=?,version=version+1 WHERE id=? AND org=?",(json.dumps(d),key,org))
    db.execute("INSERT INTO log(org,actor,action) VALUES(?,?,?)",(org,user["name"],f"{label} invoice INV-{key:05d}"))
    return {"id":key}
