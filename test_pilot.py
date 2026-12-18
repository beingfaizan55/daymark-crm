"""Run with python -m unittest -v in the extracted directory."""
import csv
import io
import shutil
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import socketserver
import threading
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

class LocalMailbox(socketserver.StreamRequestHandler):
    """Capture SMTP in memory only, without a relay or external connections."""
    def handle(self):
        self.connection.settimeout(5)
        self.wfile.write(b"220 local.test\r\n")
        for line in self.rfile:
            if line.upper().startswith(b"DATA"):
                self.wfile.write(b"354 ready\r\n")
                data=b"".join(iter_until_dot(self.rfile))
                if self.server.mode=="disconnect":
                    return
                if self.server.mode=="reject":
                    self.wfile.write(b"550 declined\r\n")
                    continue
                self.server.messages.append(data)
            self.wfile.write(b"250 OK\r\n")


def iter_until_dot(stream):
    for line in stream:
        if line==b".\r\n":
            break
        yield line


class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.smtp=socketserver.TCPServer(("127.0.0.1",0),LocalMailbox)
        cls.smtp.mode="ok"
        cls.smtp.messages=[]
        threading.Thread(target=cls.smtp.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.smtp.server_close)
        cls.addClassCleanup(cls.smtp.shutdown)
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.launch(Path(cls.temp.name)/"test.db")

    @classmethod
    def launch(cls, database):
        cls.database=database
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        cls.url=f"http://127.0.0.1:{port}/"
        cls.server=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--port",str(port),"--log-level","error"],
            env=dict(os.environ,DAYMARK_DB=str(database),DAYMARK_SMTP_MODE="local",
                     DAYMARK_MAIL_OWNER="mailer@example.com",DAYMARK_MAIL_FROM="sales@example.test",
                     DAYMARK_SMTP_HOST="127.0.0.1",DAYMARK_SMTP_PORT=str(cls.smtp.server_address[1])))
        cls.addClassCleanup(cls.server.wait,timeout=5)
        cls.addClassCleanup(cls.server.terminate)
        for _ in range(100):
            try:
                with urllib.request.urlopen(cls.url) as res:
                    assert b"Daymark" in res.read()
                return
            except OSError:
                time.sleep(.05)
        raise RuntimeError("No server")

    def setUp(self):
        self.clients={}
        self.ids={}

    def call(self,who,action,body=None,status=200):
        if who not in self.clients:
            self.clients[who]=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        request=urllib.request.Request(self.url+"api/"+action,json.dumps(body or {}).encode(),
            headers={"Content-Type":"application/json","X-Daymark":"1","X-Member":str(self.ids.get(who,0))})
        try:
            response=self.clients[who].open(request)
        except urllib.error.HTTPError as e:
            response=e
        raw=response.read()
        response.close()
        self.assertEqual(response.code,status,raw)
        if action in ("downloadDraft","downloadDocument","invoicePDF") and status==200:
            return raw
        if action in ("export","invoiceCSV") and status==200:
            return raw.decode("utf-8-sig")
        result=json.loads(raw)
        if action=="state" and status==200:
            self.ids[who]=result["me"]
        return result

    def start(self,who):
        body=dict(email=who+"@example.com",password="only-a-test",org=who,name=who,template="Consulting")
        self.call(who,"start",body)
        self.assertEqual(self.call(who,"state")["records"],[])
        return body

    def test_password_change(self):
        account=self.start("changer")
        self.call("second","login",account)
        credentials=dict(current=account["password"])
        code=self.call("changer","issueRecovery",credentials)["code"]
        change=dict(credentials,password="updated-password")
        self.call("changer","changePassword",dict(change,current="incorrect-password"),403)
        self.call("changer","changePassword",dict(change,password="short"),400)
        self.call("changer","changePassword",dict(change,password=account["password"]),400)
        self.assertEqual(self.call("changer","state")["account"]["sessions"],2)
        self.call("changer","changePassword",change)
        for client in ("second","changer"):
            self.call(client,"state",status=401)
        self.call("second","login",account,401)
        self.call("second","recover",dict(account,code=code),400)
        self.call("changer","login",dict(account,password=change["password"]))
        self.assertFalse(self.call("changer","state")["account"]["hasRecovery"])

    def test_recovery_code(self):
        account=self.start("rescue")
        other=self.start("different")
        credentials=dict(current=account["password"])
        self.call("rescue","issueRecovery",dict(current="wrong-password"),403)
        initial=self.call("rescue","issueRecovery",credentials)["code"]
        code=self.call("rescue","issueRecovery",credentials)["code"]
        self.assertNotEqual(code,initial)
        state=self.call("rescue","state")
        self.assertTrue(state["account"]["hasRecovery"])
        self.assertNotIn(code,json.dumps(state))
        self.assertNotIn(code,self.call("rescue","export"))
        reset=dict(email=account["email"],password="fresh-password",code=code)
        self.call("guest","recover",dict(reset,code=initial),400)
        self.call("guest","recover",dict(reset,email=other["email"]),400)
        self.call("guest","recover",dict(reset,password="short"),400)
        self.call("guest","recover",reset)
        self.call("guest","recover",dict(reset,password="second-attempt"),400)
        self.call("rescue","state",status=401)
        self.call("guest","state",status=401)
        self.call("guest","login",account,401)
        self.call("guest","login",reset)
        self.assertFalse(self.call("guest","state")["account"]["hasRecovery"])
        self.assertEqual(self.call("different","state")["account"]["email"],other["email"])

    def test_session_controls(self):
        account=self.start("devices")
        self.call("device2","login",account)
        self.start("unrelated")
        credentials=dict(current=account["password"])
        code=self.call("devices","issueRecovery",credentials)["code"]
        self.call("devices","revokeRecovery",{},403)
        self.call("devices","revokeRecovery",credentials)
        self.call("guest","recover",dict(account,password="changed-again",code=code),400)
        self.assertEqual(self.call("devices","signoutOthers")["count"],1)
        self.assertEqual(self.call("devices","state")["account"]["sessions"],1)
        self.call("device2","state",status=401)
        self.call("unrelated","state")

    def test_sessions(self):
        body=self.start("alpha")
        self.call("alpha","logout")
        self.call("alpha","state",status=401)
        self.call("alpha","login",body)
        self.assertEqual(self.call("alpha","state")["cfg"]["name"],"alpha")

    def test_workspaces(self):
        self.start("one")
        self.start("two")
        self.call("one","save",dict(name="Test",email="test@example.com",amount=2))
        r=self.call("one","state")["records"][0]
        self.assertFalse(self.call("two","state")["records"])
        self.call("two","save",r,404)
        self.call("two","remove",r,404)
        self.assertNotIn("test@example.com",self.call("two","export"))
        self.call("two","save",dict(name="Test",email="test@example.com",owner=self.ids["one"]),400)
        self.call("one","save",dict(r,stage="Won"))
        self.call("one","save",r,409)
        self.assertEqual(self.call("one","state")["records"][0]["stage"],"Won")

    def test_roles(self):
        self.start("boss")
        code=self.call("boss","invite")["code"]
        body=dict(email="employee@example.com",password="fictional-password",code=code,name="member")
        self.call("member","join",body)
        self.call("other","join",dict(body,email="other@example.com"),400)
        self.call("member","state")
        self.call("member","save",dict(name="Example",email="client@example.com"))
        item=self.call("boss","state")["records"][0]
        for act in ["export","invite","remove","import","preview","columns","settings","mailList","saveDraft","sendMail","discardDraft","downloadDraft"]:
            self.call("member",act,item,403)
        self.call("boss","remove",item)
        self.assertFalse(self.call("member","state")["records"])

    def test_csv(self):
        self.start("importer")
        payload={"csv":Path("leads.csv").read_text()}
        preview=self.call("importer","preview",payload)
        self.assertEqual(sum("record" in i for i in preview["rows"]),2)
        self.assertEqual(len(self.call("importer","state")["records"]),0)
        payload["signature"]=preview["signature"]
        self.assertEqual(self.call("importer","import",payload)["count"],2)
        self.call("importer","import",payload,409)
        self.call("importer","save",dict(name="=2+2",email="safe@example.com"))
        self.assertIn("'=2+2",self.call("importer","export"))

    def test_task_lifecycle(self):
        self.start("planner")
        later = dict(next="Send terms", due="2027-03-10", done=False)
        first = dict(next="Review scope", due="2027-03-02", done=False)
        undated = dict(next="Ask about renewal", due="", done=False)
        def current():
            return self.call("planner", "state")["records"][0]
        self.call("planner", "save", dict(name="Pat", email="pat@example.com",
                  amount="321.50", stage="Proposal", tasks=[later, undated, first]))
        item = current()
        self.assertEqual(item["tasks"], [first, later, undated])
        self.assertEqual((item["next"], item["due"]), ("Review scope", "2027-03-02"))
        self.call("planner", "save", dict(item, tasks=[dict(first, done=True), later, undated]))
        self.call("planner", "save", item, 409)
        self.assertIn("Send terms,2027-03-10", self.call("planner", "export"))
        self.assertEqual(current()["amount"], 321.5)
        tasks = current()["tasks"]
        for stage in ["Won", "Lost", "Proposal"]:
            self.call("planner", "save", dict(current(), stage=stage))
            self.assertEqual(current()["tasks"], tasks)
        self.call("planner", "save", dict(current(), tasks=[dict(t, done=True) for t in tasks]))
        self.assertEqual((current()["next"], current()["due"]), ("", ""))
        self.call("planner", "save", dict(current(), tasks=[first]))
        self.assertEqual(current()["next"], first["next"])

    def test_task_validation(self):
        self.start("validation")
        body = dict(name="Kai", email="kai@example.com")
        for invalid in [None, {}, [None], [{}], [dict(next="a"*255)],
                        [dict(due="2027-02-29")], [dict(due="20270301")],
                        [dict(next="Call", done=1)], [dict(due="2027-03-01", done=True)],
                        [dict(next="Call")]*101]:
            self.call("validation", "save", dict(body, tasks=invalid), 400)
        self.assertEqual(self.call("validation", "state")["records"], [])

    def test_task_compatibility(self):
        self.call("legacy", "demo")
        records = self.call("legacy", "state")["records"]
        item = next(r for r in records if r["next"])
        self.assertEqual(item["tasks"], [dict(next=item["next"], due=item["due"], done=False)])
        self.assertTrue(any(not r["tasks"] for r in records))
        item["tasks"].append(dict(next="Later"))
        self.call("legacy", "save", item)
        old = next(r for r in self.call("legacy", "state")["records"] if r["id"]==item["id"])
        del old["tasks"]
        self.call("legacy", "save", dict(old, next="Changed"))
        new = next(r for r in self.call("legacy", "state")["records"] if r["id"]==item["id"])
        self.assertEqual([t["next"] for t in new["tasks"]], ["Changed", "Later"])
        self.call("legacy", "save", dict(new, next="Updated"))
        latest = next(r for r in self.call("legacy", "state")["records"] if r["id"]==item["id"])
        self.assertEqual([t["next"] for t in latest["tasks"]], ["Updated", "Later"])

    def test_team_followups(self):
        self.start("lead")
        code = self.call("lead", "invite")["code"]
        self.call("rep", "join", dict(email="rep@example.com", password="example-test", name="Rep", code=code))
        rep = self.call("rep", "state")["me"]
        self.call("lead", "save", dict(name="Ali", email="ali@example.com", owner=rep,
                  tasks=[dict(next="Call"), dict(next="Email")]))
        item = self.call("rep", "state")["records"][0]
        self.assertEqual(item["owner"], rep)
        self.call("rep", "save", dict(item, tasks=[]), 403)
        item["tasks"][0]["done"] = True
        self.call("rep", "save", item)
        self.assertEqual(self.call("lead", "state")["records"][0]["next"], "Email")
        self.call("lead", "save", item, 409)
        self.start("outsider")
        self.assertFalse(self.call("outsider", "state")["records"])
        self.call("outsider", "save", item, 404)

    def test_mapping(self):
        self.start("agency")
        raw = Path("tests/agency.csv").read_text()
        columns = self.call("agency", "columns", dict(csv=raw))
        self.assertEqual(columns["suggested"][:2], ["", ""])
        mapping = ["name","email",*columns["suggested"][2:]]
        payload = dict(csv=raw, mapping=mapping)
        preview = self.call("agency", "preview", payload)
        self.assertEqual(preview["ignored"], ["Campaign ID"])
        self.assertEqual([r["line"] for r in preview["rows"] if "record" in r], [2,6])
        self.assertEqual([r["error"] for r in preview["rows"] if "error" in r],
                         ["Duplicate email in file","Use YYYY-MM-DD for dates.","Enter a valid email."])
        self.assertFalse(self.call("agency","state")["records"])
        payload["signature"]=preview["signature"]
        self.call("agency","import",dict(payload, csv=raw.replace(",5\n",",6\n")),409)
        self.call("agency","import",dict(payload, mapping=mapping[:-1]+["notes"]),409)
        self.assertFalse(self.call("agency","state")["records"])
        self.assertEqual(self.call("agency","import",payload)["count"],2)
        exported=list(csv.DictReader(io.StringIO(self.call("agency","export"))))
        self.assertEqual(len(exported),2)
        for row in exported:
            expected=next(r["record"] for r in preview["rows"] if r.get("record",{}).get("email")==row["Email"])
            self.assertEqual(row,dict(zip(row.keys(),[str(expected[k]) for k in
                ("name","company","email","stage","amount","next","due","detail","notes","closedOn","title")])))

    def test_close_dates(self):
        self.start("sales")
        def current():
            return self.call("sales","state")["records"][0]
        self.call("sales","save",dict(name="Ali",email="sales@example.test"))
        self.call("sales","save",dict(current(),stage="Won"))
        self.assertEqual(current()["closedOn"],self.call("sales","state")["today"])
        self.call("sales","save",dict(current(),closedOn="2020-02-29"))
        self.call("sales","save",dict(current(),closedOn="9999-01-01"),400)
        self.call("sales","save",dict(current(),closedOn="2021-02-29"),400)
        old=current()
        del old["closedOn"]
        self.call("sales","save",dict(old,notes="Updated"))
        self.assertEqual(current()["closedOn"],"2020-02-29")
        self.assertIn("2020-02-29",self.call("sales","export"))
        self.call("sales","save",dict(current(),stage="New"))
        self.assertEqual(current()["closedOn"],"")

    def test_historical_import(self):
        self.start("history")
        payload=dict(csv="Name,Email,Stage,Close date\nA,a@example.test,Won,2020-02-29\nB,b@example.test,Lost,\nC,c@example.test,New,2020-02-01")
        result=self.call("history","preview",payload)
        self.assertIn("error",result["rows"][2])
        self.call("history","import",dict(payload,signature=result["signature"]))
        records=self.call("history","state")["records"]
        self.assertEqual({r["stage"]:r["closedOn"] for r in records},{"Won":"2020-02-29","Lost":""})
        self.call("history","save",dict(records[0],notes="Keep unknown"))
        self.assertEqual(self.call("history","state")["records"][0]["closedOn"],"")

    def test_import_conflict(self):
        self.start("reviewer")
        payload={"csv":Path("leads.csv").read_text()}
        payload["signature"]=self.call("reviewer","preview",payload)["signature"]
        code=self.call("reviewer","invite")["code"]
        self.call("coworker","join",dict(name="Colleague",email="co@example.test",password="fictional-pass",code=code))
        self.call("coworker","state")
        self.call("coworker","save",dict(name="First",email="taylor@example.com"))
        self.call("reviewer","import",payload,409)
        self.assertEqual(len(self.call("reviewer","state")["records"]),1)
        review=self.call("reviewer","preview",payload)
        self.assertEqual(review["rows"][0]["error"],"Email already in workspace")
        payload["signature"]=review["signature"]
        self.assertEqual(self.call("reviewer","import",payload)["count"],1)

    def test_import_limits(self):
        self.start("limits")
        text="Name,Email\nOne,one@example.test\n"
        for mapping in [[], ["email","name",""], ["name","name"], ["name","owner"], ["name",{}]]:
            self.call("limits","preview",dict(csv=text,mapping=mapping),400)
        for raw in ["", "Name,Email\n", "Name,Email\n"+("X,x@example.com\n"*501),
                    text+"é"*250000, 'Name,Email\n"unclosed,x@example.test']:
            self.call("limits","preview",dict(csv=raw),400)
        raw="\ufeffName,Email,Notes\r\nOne,one@example.test,\"two\nlines\"\r\nOops,o@example.test\r\n"
        rows=self.call("limits","preview",dict(csv=raw))["rows"]
        self.assertEqual(rows[0]["record"]["notes"],"two\nlines")
        self.assertEqual(rows[1]["error"],"Column count mismatch.")

    def test_recovery(self):
        account=self.start("recover")
        self.start("isolated")
        self.call("recover","save",dict(name="Test",email="recover@example.test",owner=self.ids["recover"],
                  tasks=[dict(next="First",done=True),dict(next="Second",due="2027-01-20")]))
        payload={"csv":Path("leads.csv").read_text()}
        payload["signature"]=self.call("recover","preview",payload)["signature"]
        self.call("recover","import",payload)
        before=self.call("recover","state")
        self.server.terminate()
        self.server.wait(timeout=5)
        copy=Path(self.temp.name)/"restored.db"
        shutil.copyfile(Path(self.temp.name)/"test.db",copy)
        self.launch(copy)
        self.assertEqual(self.call("recover","state")["records"],before["records"])
        self.assertEqual(self.call("isolated","state")["records"],[])
        self.call("recover","logout")
        self.call("recover","login",account)
        restored=self.call("recover","state")
        self.assertEqual(restored["staff"],before["staff"])
        self.assertEqual(restored["logs"],before["logs"])
        self.call("recover","save",dict(restored["records"][0],stage="Won"))

    def settings_body(self,who):
        cfg=self.call(who,"state")["cfg"]
        return dict(name=cfg["name"],field=cfg["field"],currency=cfg["currency"],revision=cfg["revision"],
                    middle=[dict(original=s,label=s) for s in cfg["middle"]],fields=cfg["fields"])

    def test_stage_settings(self):
        self.start("ops")
        self.start("elsewhere")
        body=self.settings_body("ops")
        self.call("ops","settings",dict(body,currency="PKR",name="Agency",field="Service"))
        self.call("ops","settings",body,409)
        self.call("ops","save",dict(name="X",email="x@example.test",stage="Proposal",amount=49))
        original=self.call("ops","state")["records"][0]
        body=self.settings_body("ops")
        self.call("ops","settings",dict(body,currency="EUR"),400)
        self.call("ops","settings",dict(body,middle=[]),400)
        self.call("ops","settings",dict(body,middle=[dict(label="won")]),400)
        body["middle"].reverse()
        body["middle"][0]["label"]="Estimate"
        body["middle"].append(dict(label="Review"))
        self.call("ops","settings",body)
        state=self.call("ops","state")
        self.assertEqual(state["stages"],["New","Estimate","Consultation","Review","Won","Lost"])
        self.assertEqual(state["cfg"]["currency"],"PKR")
        self.assertEqual(state["records"][0]["stage"],"Estimate")
        self.assertEqual(state["records"][0]["amount"],49)
        self.call("ops","save",original,409)
        self.assertNotIn("Estimate",self.call("elsewhere","state")["stages"])

    def test_contact_fields(self):
        self.start("fieldtest")
        body=self.settings_body("fieldtest")
        self.call("fieldtest","settings",dict(body,fields=[dict(label="Email address",type="text")]),400)
        body["fields"]=[dict(label="Source",type="text"),dict(label="Seats",type="number"),
                        dict(label="Renewal",type="date")]
        self.call("fieldtest","settings",body)
        config=self.settings_body("fieldtest")
        source,seats,renewal=[f["key"] for f in config["fields"]]
        contact=dict(name="Client",email="client@example.test")
        self.call("fieldtest","save",{**contact,seats:"invalid"},400)
        self.call("fieldtest","save",{**contact,renewal:"2027-02-29"},400)
        payload=dict(csv="Name,Email,Source,Seats,Renewal\nBen,ben@example.test,Direct,23,2027-01-01")
        preview=self.call("fieldtest","preview",payload)
        self.assertFalse(preview["ignored"])
        self.call("fieldtest","import",dict(payload,signature=preview["signature"]))
        self.call("fieldtest","settings",dict(config,fields=[]),400)
        config["fields"][0]["label"]="Origin"
        self.call("fieldtest","settings",config)
        state=self.call("fieldtest","state")
        self.assertEqual(state["records"][0][source],"Direct")
        exported=list(csv.DictReader(io.StringIO(self.call("fieldtest","export"))))
        self.assertEqual(exported[0]["Origin"],"Direct")
        self.assertEqual(exported[0]["Seats"],"23")
        self.assertEqual(exported[0]["Renewal"],"2027-01-01")
        self.call("fieldtest","settings",dict(self.settings_body("fieldtest"),fields=[dict(label="Email",type="text")]),400)

    def test_multi_deal(self):
        self.start("repeat")
        first=dict(name="Amy",email="amy@example.test",company="Studio",amount=250,
                   title="Build",stage="Proposal",next="Call",due="2027-02-07")
        self.call("repeat","save",first)
        self.call("repeat","save",first,400)
        original=self.call("repeat","state")["records"][0]
        cid=original["contactId"]
        self.call("repeat","save",dict(contactId=cid,title="Support",amount=50,stage="Won"))
        rows=self.call("repeat","state")["records"]
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["tasks"],[])
        self.assertEqual(rows[1]["next"],"Call")
        self.assertEqual(rows[0]["email"],rows[1]["email"])
        self.call("repeat","save",dict(rows[0],name="Amy S",email="changed@example.test",company="Other"))
        self.call("repeat","save",original,409)
        state=self.call("repeat","state")
        self.assertTrue(all(r["company"]=="Other" and r["name"]=="Amy S" for r in state["records"]))
        self.assertEqual(state["records"][1]["stage"],"Proposal")
        exported=list(csv.DictReader(io.StringIO(self.call("repeat","export"))))
        self.assertEqual([r["Deal title"] for r in exported],["Support","Build"])
        self.call("repeat","remove",state["records"][0])
        self.assertEqual(self.call("repeat","state")["records"][0]["title"],"Build")
        self.call("repeat","remove",dict(state["records"][1],keepContact=True),409)
        events=self.call("repeat","history",dict(contactId=cid))["events"]
        self.assertIn("Removed deal",events[0]["description"])

    def test_companies_and_history(self):
        self.start("agency1")
        self.start("agency2")
        body=dict(name="Acme",phone="123",website="example.test",notes="Independent")
        self.call("agency1","saveCompany",body)
        self.call("agency1","saveCompany",dict(name="ACME"),400)
        company=self.call("agency1","state")["companies"][0]
        self.assertFalse(self.call("agency2","state")["companies"])
        self.call("agency2","saveCompany",company,404)
        self.call("agency2","removeCompany",company,404)
        for name in ["Pat","Dee"]:
            self.call("agency1","save",dict(name=name,email=name+"@example.test",company="acme"))
        self.call("agency1","removeCompany",company,400)
        self.call("agency1","saveCompany",dict(company,name="Acme Ltd"))
        self.call("agency1","saveCompany",company,409)
        state=self.call("agency1","state")
        self.assertEqual(len(state["companies"]),1)
        self.assertTrue(all(r["company"]=="Acme Ltd" for r in state["records"]))
        cid=state["records"][0]["contactId"]
        note=dict(contactId=cid,kind="Meeting",note="Asked for a proposal")
        self.call("agency2","interaction",note,404)
        self.call("agency2","history",note,404)
        self.call("agency2","save",dict(contactId=cid,title="No"),404)
        self.call("agency1","interaction",note)
        history=self.call("agency1","history",note)["events"]
        self.assertEqual(history[0]["actor"],"agency1")
        self.assertIn(note["note"],history[0]["description"])
        self.assertIn("Company renamed",history[1]["description"])
        self.assertNotIn(note["note"],str(self.call("agency1","history",
                         dict(contactId=state["records"][1]["contactId"]))))

    def test_legacy_migration(self):
        import sqlite3
        import customers
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE deal(id INTEGER PRIMARY KEY AUTOINCREMENT,org INTEGER,email TEXT,data TEXT,UNIQUE(org,email))")
        for i in range(1,4):
            old=dict(name="Test",email=f"test{i}@example.test",company="Example",stage="Won",
                     amount=123,owner=8,version=4,closedOn="2020-01-01",custom_abc="saved",
                     tasks=[dict(next="Send",due="",done=True)])
            db.execute("INSERT INTO deal VALUES(?,?,?,?)",(i*5,1 if i<3 else 2,old["email"],json.dumps(old)))
        db.execute("INSERT INTO deal(id) VALUES(100)")
        db.execute("DELETE FROM deal WHERE id=100")
        with db:
            customers.migrate(db)
            customers.migrate(db)
        migrated=customers.records(db,1)
        self.assertEqual(set(migrated),{5,10})
        self.assertEqual(migrated[5]["companyId"],migrated[10]["companyId"])
        self.assertNotEqual(migrated[5]["companyId"],customers.records(db,2)[15]["companyId"])
        for key in ["custom_abc","version","closedOn","amount","tasks","owner"]:
            self.assertEqual(migrated[5][key],old[key])
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertEqual(db.execute("SELECT seq FROM sqlite_sequence WHERE name='deal'").fetchone()[0],100)

    def test_outbox(self):
        self.start("mailer")
        self.call("mailer","save",dict(name="Kim",email="kim@example.test"))
        contact=self.call("mailer","state")["records"][0]
        cid=contact["contactId"]
        draft=dict(contactId=cid,subject="Quote",recipient=contact["email"],body="Hello Kim")
        self.call("mailer","saveDraft",dict(draft,subject="Quote\nInvalid"),400)
        key=self.call("mailer","saveDraft",draft)["id"]
        current=dict(draft,id=key,version=1,sender="sales@example.test",confirm=True)
        self.call("mailer","sendMail",dict(current,confirm=False),400)
        self.call("mailer","saveDraft",dict(current,subject="Revised quote"))
        self.call("mailer","sendMail",current,409)
        current["version"]=2
        self.assertEqual(self.call("mailer","sendMail",current)["status"],"Accepted")
        self.call("mailer","sendMail",current,409)
        self.assertEqual(len(self.smtp.messages),1)
        self.assertIn(b"Subject: Revised quote",self.smtp.messages[0])
        self.assertIn(b"To: kim@example.test",self.smtp.messages[0])
        self.assertEqual(self.call("mailer","mailList",draft)["items"][0]["status"],"Accepted")
        self.assertIn("Local SMTP accepted",self.call("mailer","history",draft)["events"][0]["description"])
        for mode,expected in [("reject","Failed"),("disconnect","Unknown")]:
            self.smtp.mode=mode
            current.update(id=self.call("mailer","saveDraft",draft)["id"],version=1)
            self.assertEqual(self.call("mailer","sendMail",current)["status"],expected)
            self.call("mailer","sendMail",current,409)
        self.smtp.mode="ok"

    def test_draft_controls(self):
        self.start("offline")
        self.start("unlinked")
        self.call("offline","save",dict(name="Kim",email="kim@example.test"))
        contact=self.call("offline","state")["records"][0]
        draft=dict(contactId=contact["contactId"],subject="Quote",recipient=contact["email"],body="Hello Kim")
        draft.update(id=self.call("offline","saveDraft",draft)["id"],version=1)
        self.assertFalse(self.call("offline","mailList",draft)["sender"])
        self.call("offline","sendMail",dict(draft,confirm=True),409)
        self.call("unlinked","mailList",draft,404)
        self.call("unlinked","downloadDraft",draft,404)
        self.assertIn(b"X-Unsent: 1",self.call("offline","downloadDraft",draft))
        self.call("offline","save",dict(contact,email="other@example.test"))
        self.call("offline","downloadDraft",draft,409)
        self.call("offline","sendMail",draft,409)
        self.call("offline","discardDraft",draft)
        self.assertEqual(self.call("offline","mailList",draft)["items"],[])

    def test_documents(self):
        self.start("quotes")
        self.start("otherfirm")
        self.call("quotes","save",dict(name="Pat",email="pat@example.test",amount="215"))
        deal=self.call("quotes","state")["records"][0]
        body=dict(kind="Quotation",title="Retainer",deal=deal["id"],scope="Review & planning",
                  items=[dict(description="Hours",qty=3,cents=1010),dict(description="Materials",qty=1,cents=5)])
        self.call("otherfirm","saveDocument",body,404)
        for invalid in [[],[dict(description="A",qty=0,cents=1)],[dict(description="A",qty=1,cents=-1)]]:
            self.call("quotes","saveDocument",dict(body,items=invalid),400)
        self.call("quotes","saveDocument",dict(body,valid="2001-01-01"),400)
        self.call("quotes","saveDocument",dict(body,total=1))
        def latest():
            return self.call("quotes","state")["documents"][0]
        doc=latest()
        self.assertEqual(doc["total"],3035)
        self.assertFalse(self.call("otherfirm","state")["documents"])
        self.call("otherfirm","downloadDocument",doc,404)
        self.assertTrue(self.call("quotes","downloadDocument",doc).startswith(b"%PDF-"))
        self.call("quotes","saveDocument",dict(doc,title="Updated retainer"))
        self.call("quotes","saveDocument",doc,409)
        self.call("quotes","documentStatus",dict(latest(),status="Accepted"),409)
        self.call("quotes","documentStatus",dict(latest(),status="Shared"))
        self.call("quotes","saveDocument",latest(),409)
        self.call("quotes","documentStatus",dict(latest(),status="Accepted"))
        self.call("quotes","deleteDocument",latest(),409)
        self.call("quotes","remove",deal,409)
        self.assertEqual(self.call("quotes","state")["records"][0]["stage"],"New")
        self.assertIn("Accepted quotation",self.call("quotes","history",dict(contactId=deal["contactId"]))["events"][0]["description"])

    def test_document_files(self):
        import base64
        self.start("files")
        self.call("files","save",dict(name="Casey",email="casey@example.test"))
        key=self.call("files","state")["records"][0]["id"]
        body=dict(deal=key,filename="brief.txt",content=base64.b64encode(b"New brief").decode())
        for bad in ["../brief.txt","bad.pdf","invalid.exe"]:
            self.call("files","uploadDocument",dict(body,filename=bad),400)
        self.call("files","uploadDocument",body)
        doc=self.call("files","state")["documents"][0]
        self.assertNotIn("content",doc)
        self.assertEqual(self.call("files","downloadDocument",doc),b"New brief")
        code=self.call("files","invite")["code"]
        self.call("writer","join",dict(name="Writer",email="writer@example.test",password="only-a-test",code=code))
        self.call("writer","state")
        self.call("writer","deleteDocument",doc,403)
        self.call("files","deleteDocument",doc)
        self.assertFalse(self.call("files","state")["documents"])

    def test_invoice_payments(self):
        self.start("billing")
        self.call("billing","save",dict(name="Pat",email="pat@example.test",stage="Proposal"))
        record=self.call("billing","state")["records"][0]
        draft=dict(title="Design",deal=record["id"],issued="2020-01-01",due="2020-02-01",
                   requestId="issue-invoice-12345",items=[dict(description="Hours",qty=3,cents=1005)])
        def current():
            return self.call("billing","state")["invoices"][0]
        self.call("billing","issueInvoice",dict(draft,due="2019-01-01"),400)
        self.call("billing","issueInvoice",dict(draft,total=1))
        self.call("billing","issueInvoice",draft,409)
        inv=current()
        self.assertEqual((inv["status"],inv["balance"]),("Overdue",3015))
        pay=dict(id=inv["id"],version=1,date="2020-01-23",method="Cash",cents=1000)
        for cents in (-5,0,3016,True,1.5):
            self.call("billing","recordPayment",dict(pay,cents=cents),400)
        self.call("billing","recordPayment",dict(pay,date="2019-01-01"),400)
        self.call("billing","recordPayment",dict(pay,date="9999-01-01"),400)
        self.call("billing","recordPayment",pay)
        self.call("billing","recordPayment",pay,409)
        self.assertEqual(current()["balance"],2015)
        self.call("billing","voidInvoice",dict(current(),reason="Wrong entry"),409)
        self.call("billing","recordPayment",dict(pay,version=2,cents=2015))
        self.assertEqual(current()["status"],"Paid")
        self.assertTrue(self.call("billing","invoicePDF",current()).startswith(b"%PDF-"))
        self.call("billing","reversePayment",dict(current(),index=0,reason="Duplicate"))
        self.assertEqual(current()["balance"],1000)
        self.call("billing","reversePayment",dict(current(),index=0,reason="Again"),409)
        csvrow=next(csv.DictReader(io.StringIO(self.call("billing","invoiceCSV"))))
        self.assertEqual((csvrow["Paid"],csvrow["Balance"]),("20.15","10.00"))
        self.call("billing","reversePayment",dict(current(),index=1,reason="Duplicate"))
        self.call("billing","voidInvoice",dict(current(),reason="Incorrect customer"))
        self.assertEqual((current()["status"],current()["balance"]),("Void",0))
        self.call("billing","recordPayment",dict(pay,version=current()["version"]),409)
        self.call("billing","remove",record,409)
        self.assertEqual(self.call("billing","state")["records"][0]["stage"],"Proposal")

    def test_invoice_conversion_and_access(self):
        self.start("finance")
        self.start("separate")
        self.call("finance","save",dict(name="Kim",email="kim@example.test"))
        state=self.call("finance","state")
        deal=state["records"][0]
        doc=self.call("finance","saveDocument",dict(kind="Quotation",title="Design",deal=deal["id"],
                     items=[dict(description="Work",qty=2,cents=2500)]))
        body=dict(source=doc["id"],issued=state["today"],due=state["today"],requestId="source-invoice-0001")
        self.call("finance","issueInvoice",body,409)
        for version,status in enumerate(["Shared","Accepted"],1):
            self.call("finance","documentStatus",dict(doc,version=version,status=status))
        self.call("separate","issueInvoice",body,404)
        self.call("finance","issueInvoice",dict(body,total=1))
        self.call("finance","issueInvoice",dict(body,requestId="source-invoice-0002"),409)
        inv=self.call("finance","state")["invoices"][0]
        self.assertEqual((inv["status"],inv["total"]),("Unpaid",5000))
        self.call("finance","recordPayment",dict(inv,date=state["today"],method="Check",cents=100))
        self.assertEqual(self.call("finance","state")["invoices"][0]["status"],"Partial")
        self.assertEqual(self.call("separate","state")["invoices"],[])
        self.call("separate","invoicePDF",inv,404)
        self.call("separate","recordPayment",inv,404)
        code=self.call("finance","invite")["code"]
        self.call("assistant","join",dict(name="Assistant",email="assistant@example.test",password="only-a-test",code=code))
        self.assertEqual(self.call("assistant","state")["invoices"],[])
        for action in ["issueInvoice","recordPayment","reversePayment","invoicePDF","invoiceCSV","voidInvoice"]:
            self.call("assistant",action,inv,403)

    def test_access_matrix(self):
        self.start("director")
        self.start("outside")
        invite=self.call("director","invite",dict(role="Viewer"))
        login=dict(email="watch@example.test",password="only-a-test",name="Wendy",**invite)
        self.call("watch","join",login)
        uid=self.call("watch","state")["me"]
        for action in ("save","saveCompany","interaction","export","invite","uploadDocument","automation","changeAccess"):
            self.call("watch",action,{},403)
        change=dict(member=uid,previous="Viewer",previousGrants=[],role="Member",grants=["export"])
        self.call("outside","changeAccess",change,404)
        self.call("director","changeAccess",change)
        self.call("director","changeAccess",change,409)
        self.call("watch","state",status=401)
        self.call("watch","login",login)
        self.call("watch","export")
        self.call("watch","invite",status=403)
        self.call("director","changeAccess",dict(change,previous="Member",previousGrants=["export"],role="Manager"))
        self.call("watch","login",login)
        self.call("watch","invite",dict(role="Manager"),403)
        code=self.call("watch","invite")["code"]
        self.call("watch","automation",{},403)
        self.call("watch","preview",dict(csv="Name,Email\nAmy,amy@example.com"))
        self.call("director","changeAccess",dict(change,previous="Manager",previousGrants=["export","import","invite"],role="Suspended"))
        self.call("watch","login",login,403)
        self.call("late","join",dict(login,email="late@example.test",code=code),400)
        self.call("director","save",dict(name="Test",email="test@example.com",owner=uid),400)

    def test_automatic_followups(self):
        self.start("trigger")
        config=dict(revision=0,lead=1,rules=[dict(stage=s,step="Kickoff",days=1) for s in ("New","Proposal")])
        self.call("trigger","automation",config)
        self.call("trigger","automation",config,409)
        self.call("trigger","automation",dict(config,revision=1,lead=-1),400)
        self.call("trigger","save",dict(name="Test",email="test@example.com"))
        state=self.call("trigger","state")
        item,=state["inbox"]["items"]
        self.assertTrue(item["unassigned"])
        self.assertEqual(item["step"],"Kickoff")
        self.assertFalse(self.call("trigger","muteReminder",dict(item=item["key"]))["items"])
        self.call("trigger","muteReminder",dict(item=item["key"]),409)
        self.assertEqual(self.call("trigger","restoreReminders")["items"],[item])
        self.call("trigger","save",dict(state["records"][0],stage="Proposal"))
        deal=self.call("trigger","state")["records"][0]
        self.assertEqual(len(deal["tasks"]),1)
        self.call("trigger","save",dict(deal,stage="Won"))
        self.assertFalse(self.call("trigger","reminders")["items"])

    def test_installation_recovery(self):
        import operations, sqlite3, contextlib
        self.start("operator")
        self.call("operator","backupNow",status=403)
        self.call("operator","save",dict(name="Test",email="buyer@example.test"))
        def manage(action):
            subprocess.run([sys.executable,"operations.py","--db",str(self.database),action,
                            "operator@example.com"],check=True,stdout=subprocess.PIPE)
        manage("designate")
        self.call("operator","invite")
        self.call("operator","issueRecovery",dict(current="only-a-test"))
        panel=self.call("operator","backupNow")
        source=operations.folder(self.database)/panel["backups"][0]["name"]
        self.assertIn("manual",source.name)
        destination=self.database.parent/"drill.db"
        operations.copy_verified(source,destination)
        with self.assertRaises(FileExistsError):
            operations.copy_verified(source,destination)
        with contextlib.closing(sqlite3.connect(destination)) as db:
            operations.verify(db)
            for table in ("invitation","session","recovery","operator"):
                self.assertFalse(db.execute("SELECT * FROM "+table).fetchone())
            self.assertTrue(db.execute("SELECT 1 FROM deal JOIN member USING(org) WHERE member.email='operator@example.com'").fetchone())
        manage("revoke")
        self.call("operator","adminOverview",status=403)
        self.assertTrue(self.call("operator","state")["account"]["hasRecovery"])
        operations.backup(self.database)
        self.assertIsNone(operations.backup(self.database))
        self.assertTrue(source.exists())

    def test_sample(self):
        self.call("sample","demo")
        self.assertEqual(len(self.call("sample","state")["records"]),10)

if __name__=="__main__":
    unittest.main()
