"""Deal documents. Prices are integer hundredths of the workspace currency."""
import base64
import binascii
import io
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from customers import event, require


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sales_document(
      id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL,
      deal INTEGER NOT NULL REFERENCES deal(id) ON DELETE CASCADE,
      version INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL,
      data TEXT NOT NULL, attachment BLOB, updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE INDEX IF NOT EXISTS docs_by_org ON sales_document(org,deal)")


def listing(db, org):
    return [dict(json.loads(r["data"]), id=r["id"], deal=r["deal"], status=r["status"],
                 version=r["version"], updated=r["updated"]) for r in db.execute(
        "SELECT id,deal,status,data,version,updated FROM sales_document WHERE org=? ORDER BY id DESC",(org,))]


def clean(body, text, check_date):
    kind=body.get("kind")
    require(kind in ("Proposal","Quotation"),"Choose a proposal or quotation.")
    title=text(body.get("title"),120)
    require(title,"Enter a document title.")
    valid=check_date(body.get("valid",""))
    require(not valid or valid>=date.today().isoformat(),"Choose today or a future expiration date.")
    items=body.get("items")
    require(isinstance(items,list) and 1<=len(items)<=50,"Add 1–50 line items.")
    lines=[]
    total=0
    for item in items:
        require(isinstance(item,dict),"Invalid line item.")
        name=text(item.get("description"),200)
        qty=item.get("qty")
        cents=item.get("cents")
        require(name and type(qty) is int and 1<=qty<=99999,"Enter a description and a quantity from 1 to 99,999.")
        require(type(cents) is int and 0<=cents<=999999999,"Enter a unit price up to 9,999,999.99.")
        total+=qty*cents
        lines.append(dict(description=name,qty=qty,cents=cents))
    require(total<=999999999999,"Document total exceeds 9,999,999,999.99.")
    return dict(kind=kind,title=title,valid=valid,items=lines,total=total,
                scope=text(body.get("scope",""),5000),terms=text(body.get("terms",""),3000))


def attachment(body,text):
    name=text(body.get("filename"),150)
    require(re.fullmatch(r"[\w .()-]+\.(pdf|txt)",name,re.I) and not name.startswith("."),
            "Choose a PDF or TXT file with a simple filename.")
    raw=body.get("content")
    require(isinstance(raw,str) and 0<len(raw)<=4000000,"File must be at most 3 MB.")
    try:
        blob=base64.b64decode(raw,validate=True)
        if name.lower().endswith(".pdf"):
            require(blob.startswith(b"%PDF-") and b"%%EOF" in blob[-1024:],"Invalid PDF file.")
        else:
            require("\x00" not in blob.decode("utf-8"),"Choose a UTF-8 text file.")
    except (binascii.Error,ValueError):
        require(False,"Invalid file content.")
    return dict(kind="File",title=name,size=len(blob)),blob


def handle(db,user,action,b,cfg,records,text,check_date):
    org=user["org"]
    key=b.get("id",0)
    require(type(key) is int,"Invalid document.")
    row=None
    if key or action not in ("saveDocument","uploadDocument"):
        row=db.execute("SELECT * FROM sales_document WHERE id=? AND org=?",(key,org)).fetchone()
        require(row,"Document unavailable.",404)
        require(row["version"]==b.get("version"),"Document changed. Reload and try again.",409)
    deal=row["deal"] if row else b.get("deal")
    require(type(deal) is int and deal in records,"Deal unavailable.",404)
    r=records[deal]
    if row:
        doc=json.loads(row["data"])
    if action=="downloadDocument":
        if row["attachment"] is not None:
            content,filename,mime=row["attachment"],doc["title"],"application/octet-stream"
        else:
            content=render_pdf(doc,key,row["status"])
            filename,mime=f"Daymark-{key:05d}.pdf","application/pdf"
        return Response(content,media_type=mime,headers={
            "Content-Disposition":"attachment; filename*=UTF-8''"+quote(filename,safe=""),
            "X-Content-Type-Options":"nosniff"})
    if action in ("saveDocument","uploadDocument"):
        require(not row or (row["status"]=="Draft" and action=="saveDocument"),"Only drafts can be edited.",409)
        blob=None
        if action=="uploadDocument":
            doc,blob=attachment(b,text)
            status="Filed"
        else:
            doc=clean(b,text,check_date)
            status="Draft"
        doc.update(business=cfg["name"],currency=cfg["currency"],customer=r["name"],company=r["company"],
                   email=r["email"],created=date.today().isoformat(),author=user["name"])
        if row:
            db.execute("UPDATE sales_document SET data=?,version=version+1,updated=CURRENT_TIMESTAMP WHERE org=? AND id=?",
                       (json.dumps(doc),org,key))
            label="Revised"
        else:
            key=db.execute("INSERT INTO sales_document(org,deal,status,data,attachment) VALUES(?,?,?,?,?) RETURNING id",
                           (org,deal,status,json.dumps(doc),blob)).fetchone()["id"]
            label="Filed" if blob else "Created"
    elif action=="documentStatus":
        status=b.get("status")
        transitions={"Draft":["Shared"],"Shared":["Accepted","Declined","Withdrawn"]}
        require(status in transitions.get(row["status"],[]),"Invalid status change.",409)
        if status in ("Shared","Accepted"):
            require(not doc["valid"] or doc["valid"]>=date.today().isoformat(),"This document has expired.")
        db.execute("UPDATE sales_document SET status=?,version=version+1,updated=CURRENT_TIMESTAMP WHERE id=? AND org=?",
                   (status,key,org))
        label=status
    else:
        require(action=="deleteDocument" and user["role"]=="Owner","Owner access required.",403)
        require(row["status"] in ("Draft","Filed"),"Shared documents are retained.",409)
        db.execute("DELETE FROM sales_document WHERE org=? AND id=?",(org,key))
        label="Removed"
    description=f'{label} {doc["kind"].lower()} #{key:05d} · {doc["title"]}'
    event(db,org,r["contactId"],user["name"],description)
    db.execute("INSERT INTO log(org,actor,action) VALUES(?,?,?)",(org,user["name"],description))
    return {"id":key}


def price(cents):
    return f"{cents//100:,}.{cents%100:02d}"


font,bold="Helvetica","Helvetica-Bold"
font_dir=Path("/usr/share/fonts/truetype/dejavu")
if all((font_dir/f).exists() for f in ("DejaVuSans.ttf","DejaVuSans-Bold.ttf")):
    font,bold="DaymarkRegular","DaymarkBold"
    pdfmetrics.registerFont(TTFont(font,str(font_dir/"DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(bold,str(font_dir/"DejaVuSans-Bold.ttf")))


def render_pdf(d,key,status):
    bill=d["kind"]=="Invoice"
    number=f"INV-{key:05d}" if bill else f"#{key:05d}"
    dates=(f'Issued {d["created"]}   /   Due {d["due"]}' if bill else
           f'Prepared {d["created"]}   /   Valid until {d["valid"] or "Open"}')
    out=io.BytesIO()
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=46,rightMargin=46,topMargin=83,bottomMargin=60,
                          title=d["title"],author=d["business"])
    ink,green,muted="#143638","#13654F","#526968"
    def paragraph(value,size=10,face=font,color=ink,align=0):
        style=ParagraphStyle("text",fontName=face,fontSize=size,leading=size*1.45,
                             textColor=colors.HexColor(color),alignment=align)
        return Paragraph(escape(str(value)).replace("\n","<br/>"),style)
    def page(canvas,_):
        canvas.setFillColor(colors.HexColor(ink))
        canvas.rect(0,784,A4[0],58,stroke=0,fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont(bold,12)
        canvas.drawString(51,807,d["kind"].upper())
        canvas.setFont(font,10)
        canvas.drawRightString(544,807,f"{number}   /   {status}")
        canvas.setStrokeColor(colors.HexColor("#D9E6DF"))
        canvas.line(51,43,544,43)
        canvas.setFont(font,8)
        canvas.setFillColor(colors.HexColor(muted))
        canvas.drawString(51,26,f'{d["kind"]} {number}   /   {d["currency"]}')
        canvas.drawRightString(544,26,f"Page {canvas.getPageNumber()}")
    story=[paragraph(d["title"],21,bold),Spacer(1,6),
           paragraph(dates,9,font,muted),Spacer(1,19)]
    parties=Table([[paragraph("FROM",8,bold,green),paragraph("PREPARED FOR",8,bold,green)],
                   [paragraph(d["business"],11,bold),paragraph(d["customer"],11,bold)],
                   ["",paragraph("\n".join(filter(None,[d["company"],d["email"]])),9,font,muted)]],
                  colWidths=[245,245],hAlign="LEFT")
    parties.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),0)]))
    story.extend([parties,Spacer(1,16)])
    def section(name,body):
        if body:
            heading=paragraph(name,11,bold,green)
            heading.keepWithNext=True
            story.extend([heading,Spacer(1,4),paragraph(body),Spacer(1,16)])
    section("Scope",d["scope"])
    rows=[[paragraph(v,8,bold,"#FFFFFF",2 if i else 0)
           for i,v in enumerate(["DESCRIPTION","QTY","UNIT PRICE","AMOUNT"])]]
    for item in d["items"]:
        rows.append([paragraph(item["description"],9),paragraph(item["qty"],9,font,ink,2),
                     paragraph(price(item["cents"]),9,font,ink,2),
                     paragraph(price(item["cents"]*item["qty"]),9,bold,ink,2)])
    table=Table(rows,colWidths=[210,55,101,124],repeatRows=1,hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor(ink)),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#EDF5F1"),colors.white]),
        ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),9),
        ("BOTTOMPADDING",(0,0),(-1,-1),9)]))
    story.extend([table,Spacer(1,12),paragraph(f'Total    {d["currency"]} {price(d["total"])}',15,bold,green,2),Spacer(1,22)])
    if bill:
        story.extend([paragraph(f'Payments recorded    {d["currency"]} {price(d["paid"])}',10,font,muted,2),
                      paragraph(f'Balance due    {d["currency"]} {price(d["balance"])}',14,bold,ink,2),Spacer(1,18)])
    section("Terms",d["terms"])
    doc.build(story,onFirstPage=page,onLaterPages=page)
    return out.getvalue()
