"""Server-side adapters for dedicated, workspace-specific business channels."""
import base64
import hashlib
import hmac
import http.client
import imaplib
import json
import os
import re
import ssl
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from urllib.parse import parse_qs, urlencode

import outbox
from customers import require

SOCIAL = ("Facebook", "Instagram", "WhatsApp")
CHANNELS = ("Email", *SOCIAL, "SMS", "Call")
MAIL_HOSTS = {"Gmail": "imap.gmail.com", "Outlook": "outlook.office365.com"}


def config(org):
    # Keep account secrets out of the database, backups and client responses.
    try:
        value = json.loads(os.getenv(f"DAYMARK_CHANNELS_{org}", "{}"))
    except ValueError:
        return {}
    return value if isinstance(value, dict) and all(isinstance(v, str) for v in value.values()) else {}


def ready(c, channel):
    if channel == "SMS":
        return bool(re.fullmatch(r"AC[a-fA-F0-9]{32}", c.get("sid", "")) and c.get("sms_from") and c.get("auth"))
    if channel == "Email":
        return bool(c.get("provider") in MAIL_HOSTS and c.get("mailbox") and c.get("oauth"))
    if channel in SOCIAL:
        prefix = channel.lower()
        return bool(c.get("app_secret") and c.get("verify") and c.get(prefix+"_token")
                    and c.get(prefix+"_id", "").isdigit() and re.fullmatch(r"v[0-9]+\.0", c.get("version", "")))
    return False


def meta_events(c, raw, signature):
    expected = "sha256=" + hmac.new(c.get("app_secret", "").encode(), raw, hashlib.sha256).hexdigest()
    require(c.get("app_secret") and hmac.compare_digest(expected.encode(), signature.encode()), "Invalid signature.", 403)
    try:
        data = json.loads(raw)
        channel = {"page": "Facebook", "instagram": "Instagram", "whatsapp_business_account": "WhatsApp"}[data["object"]]
        require(ready(c, channel), "Channel unavailable.", 403)
        identity = c[channel.lower()+"_id"]
        events = []
        for entry in data["entry"]:
            if channel == "WhatsApp":
                for change in entry.get("changes", []):
                    value = change["value"]
                    if str(value["metadata"]["phone_number_id"]) != identity:
                        continue
                    for m in value.get("messages", []):
                        events.append((channel, "+"+m["from"], m["id"], m.get("text", {}).get("body") or "[Non-text message]"))
            elif str(entry["id"]) == identity:
                for item in entry.get("messaging", []):
                    m = item.get("message")
                    if m and not m.get("is_echo") and str(item["recipient"]["id"]) == identity:
                        events.append((channel, str(item["sender"]["id"]), m["mid"], m.get("text") or "[Non-text message]"))
        return events
    except (KeyError, TypeError, ValueError, AttributeError):
        require(False, "Invalid Meta event.")


def sms_events(c, raw, url, signature):
    require(ready(c, "SMS"), "Channel unavailable.", 403)
    try:
        values = parse_qs(raw.decode(), keep_blank_values=True, max_num_fields=100)
    except ValueError:
        require(False, "Invalid event.")
    require(all(len(v) == 1 for v in values.values()), "Duplicate fields.")
    fields = {k: v[0] for k, v in values.items()}
    signed = url + "".join(k + fields[k] for k in sorted(fields))
    expected = base64.b64encode(hmac.new(c["auth"].encode(), signed.encode(), hashlib.sha1).digest())
    require(hmac.compare_digest(expected, signature.encode()) and fields.get("AccountSid") == c["sid"]
            and fields.get("To") == c["sms_from"], "Invalid SMS event.", 403)
    return [("SMS", fields.get("From"), fields.get("MessageSid"), fields.get("Body") or "[Non-text message]")]


def send(c, channel, address, body):
    if channel == "SMS":
        host = "api.twilio.com"
        path = f'/2010-04-01/Accounts/{c["sid"]}/Messages.json'
        payload = urlencode({"To": address, "From": c["sms_from"], "Body": body})
        auth = "Basic " + base64.b64encode((c["sid"]+":"+c["auth"]).encode()).decode()
        mime = "application/x-www-form-urlencoded"
    else:
        prefix = channel.lower()
        host = "graph.facebook.com"
        path = f'/{c["version"]}/{c[prefix+"_id"]}/messages'
        auth = "Bearer " + c[prefix+"_token"]
        mime = "application/json"
        if channel == "WhatsApp":
            data = dict(messaging_product="whatsapp", to=address.lstrip("+"), type="text", text=dict(body=body))
        else:
            data = dict(recipient=dict(id=address), message=dict(text=body))
            if channel == "Facebook":
                data["messaging_type"] = "RESPONSE"
        payload = json.dumps(data)
    conn = http.client.HTTPSConnection(host, timeout=10)
    try:
        conn.request("POST", path, payload, {"Authorization": auth, "Content-Type": mime})
        response = conn.getresponse()
        if 200 <= response.status < 300:
            return "Accepted"
        return "Failed" if 400 <= response.status < 500 else "Unknown"
    except (OSError, http.client.HTTPException, ValueError):
        return "Unknown"
    finally:
        conn.close()


def fetch_mail(c):
    """Read a small recent window without marking messages read."""
    require(ready(c, "Email"), "Configure a dedicated mailbox and access token first.", 409)
    messages = []
    try:
        with imaplib.IMAP4_SSL(MAIL_HOSTS[c["provider"]], ssl_context=ssl.create_default_context(), timeout=12) as box:
            token = f'user={c["mailbox"]}\x01auth=Bearer {c["oauth"]}\x01\x01'.encode()
            box.authenticate("XOAUTH2", lambda challenge: b"" if challenge else token)
            ok, count = box.select("INBOX", readonly=True)
            require(ok == "OK", "Mailbox unavailable.", 502)
            total = int(count[0])
            if not total:
                return []
            ok, rows = box.fetch(f"{max(1,total-24)}:{total}", "(BODY.PEEK[]<0.65536>)")
            require(ok == "OK", "Could not read messages.", 502)
            for row in rows:
                if not isinstance(row, tuple):
                    continue
                msg = BytesParser(policy=policy.default).parsebytes(row[1])
                address = parseaddr(str(msg.get("From", "")))[1].lower()
                if not outbox.valid_mailbox(address) or address == c["mailbox"].lower():
                    continue
                part = msg.get_body(preferencelist=("plain",))
                body = part.get_content() if part else "[Open original email to see content]"
                key = hashlib.sha256(row[1]).hexdigest()
                messages.append(("Email", address, key, (str(msg.get("Subject", ""))+"\n"+body)[:8000]))
    except (OSError, imaplib.IMAP4.error, ValueError, LookupError, TypeError):
        require(False, "Mailbox sync failed. Check the account and OAuth token.", 502)
    return messages
