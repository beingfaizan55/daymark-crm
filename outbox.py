"""Private drafts and explicit, single-recipient SMTP submission."""
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid

from fastapi.responses import Response

from customers import event, require


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS outgoing(
        id INTEGER PRIMARY KEY AUTOINCREMENT, org INTEGER NOT NULL, member INTEGER NOT NULL,
        contact INTEGER NOT NULL REFERENCES contact(id) ON DELETE CASCADE,
        recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Draft', version INTEGER NOT NULL DEFAULT 1,
        updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
    # This app runs one server process. A restart interrupts any in-flight send.
    db.execute("UPDATE outgoing SET status='Unknown' WHERE status='Sending'")
    db.execute("CREATE INDEX IF NOT EXISTS outgoing_contact ON outgoing(org,member,contact)")


def valid_mailbox(value):
    # A single plain mailbox, without display names or additional recipients.
    return bool(re.fullmatch(r"[A-Za-z0-9_+%'-]+(?:\.[A-Za-z0-9_+%'-]+)*@"
                             r"(?:[A-Za-z0-9-]+\.)+[A-Za-z0-9-]+", value))


def configuration(user):
    if user["role"] != "Owner" or os.getenv("DAYMARK_MAIL_OWNER") != user["email"]:
        return None
    env = os.environ
    host = env.get("DAYMARK_SMTP_HOST","")
    sender = env.get("DAYMARK_MAIL_FROM","")
    mode = env.get("DAYMARK_SMTP_MODE","starttls")
    try:
        port = int(env.get("DAYMARK_SMTP_PORT","465" if mode=="ssl" else "587"))
    except ValueError:
        return None
    if not host or not valid_mailbox(sender) or not 1<=port<=65535:
        return None
    if mode == "local":
        if host != "127.0.0.1":
            return None
    elif mode not in ("ssl","starttls") or not (env.get("DAYMARK_SMTP_USER") and env.get("DAYMARK_SMTP_PASSWORD")):
        return None
    return host,port,mode,sender


def message(row, sender=None):
    require(valid_mailbox(row["recipient"]), "Use a single valid email address on this contact.")
    msg = EmailMessage(policy=SMTP)
    if sender:
        msg["From"] = sender
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain=sender.split("@")[1])
    else:
        msg["X-Unsent"] = "1"
    msg["To"] = row["recipient"]
    msg["Subject"] = row["subject"]
    msg.set_content(row["body"],charset="utf-8",cte="quoted-printable")
    return msg


def submit(config, msg):
    host,port,mode,sender = config
    client = None
    submitting = False
    try:
        if mode=="ssl":
            client = smtplib.SMTP_SSL(host,port,timeout=10,context=ssl.create_default_context())
        else:
            client = smtplib.SMTP(host,port,timeout=10)
            if mode=="starttls":
                client.starttls(context=ssl.create_default_context())
        if mode!="local":
            client.login(os.environ["DAYMARK_SMTP_USER"],os.environ["DAYMARK_SMTP_PASSWORD"])
        submitting = True
        client.send_message(msg,from_addr=sender,to_addrs=[str(msg["To"])])
        return "Accepted"
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPResponseException):
        return "Failed"
    except (OSError, smtplib.SMTPException, UnicodeError, ValueError):
        return "Unknown" if submitting else "Failed"
    finally:
        if client:
            try:
                client.close()
            except OSError:
                pass


def handle(db, user, action, b, text):
    require(user["role"]=="Owner","Owner access required.",403)
    cid=b.get("contactId")
    org,uid=user["org"],user["id"]
    require(type(cid) is int,"Contact unavailable.",404)
    contact=db.execute("SELECT email FROM contact WHERE org=? AND id=?",(org,cid)).fetchone()
    require(contact,"Contact unavailable.",404)
    scoped=(org,uid,cid)
    config=configuration(user)
    if action=="mailList":
        rows=db.execute("""SELECT id,recipient,subject,body,status,version,updated FROM outgoing
            WHERE org=? AND member=? AND contact=? ORDER BY updated DESC,id DESC""",scoped)
        return dict(items=[dict(r) for r in rows],recipient=contact["email"],
                    sender=config[3] if config else "",local=bool(config and config[2]=="local"))
    key=b.get("id",0)
    require(type(key) is int,"Invalid message.")
    if key or action!="saveDraft":
        row=db.execute("SELECT * FROM outgoing WHERE org=? AND member=? AND contact=? AND id=?",
                       (*scoped,key)).fetchone()
        require(row,"Message unavailable.",404)
        require(row["version"]==b.get("version") and row["status"] in ("Draft","Failed"),
                "Message changed or already submitted. Reopen the outbox.",409)
    if action=="discardDraft":
        db.execute("DELETE FROM outgoing WHERE id=? AND org=?",(key,org))
        return {}
    require(b.get("recipient")==contact["email"],"Recipient changed. Review the contact again.",409)
    if action=="saveDraft":
        subject=text(b.get("subject",""),200)
        body=text(b.get("body",""),10000)
        require(subject and subject.isprintable() and body,"Enter a single-line subject and a message.")
        if key:
            db.execute("""UPDATE outgoing SET subject=?,body=?,recipient=?,status='Draft',
                       updated=CURRENT_TIMESTAMP,version=version+1 WHERE id=? AND org=?""",
                       (subject,body,contact["email"],key,org))
        else:
            key=db.execute("""INSERT INTO outgoing(org,member,contact,recipient,subject,body)
                            VALUES(?,?,?,?,?,?) RETURNING id""",(*scoped,contact["email"],subject,body)).fetchone()["id"]
        return {"id":key}
    require(row["recipient"]==contact["email"],"Recipient changed. Edit and save the draft again.",409)
    if action=="downloadDraft":
        return Response(message(row).as_bytes(),media_type="message/rfc822",
                        headers={"Content-Disposition":'attachment; filename="daymark-draft.eml"'})
    require(config,"SMTP is not configured for this account.",409)
    require(b.get("confirm") is True and b.get("sender")==config[3],"Review and confirm the sender.",400)
    msg=message(row,config[3])
    # Claim this exact version before network I/O. Never retry uncertain submissions.
    db.execute("UPDATE outgoing SET status='Sending',version=version+1,updated=CURRENT_TIMESTAMP WHERE id=? AND org=?",
               (key,org))
    db.commit()
    status=submit(config,msg)
    if hasattr(db,"scope"):
        db.scope(org,uid)
    else:
        db.execute("BEGIN IMMEDIATE")
    db.execute("UPDATE outgoing SET status=?,updated=CURRENT_TIMESTAMP WHERE id=? AND org=?",
               (status,key,org))
    if status=="Accepted":
        label="Local SMTP accepted" if config[2]=="local" else "SMTP accepted"
        event(db,org,cid,user["name"],f'{label} · {row["recipient"]} · {row["subject"]}')
    return {"status":status}
