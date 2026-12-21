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
    pg=os.getenv("DAYMARK_TEST_POSTGRES")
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
        env=cls.admin_env()
        env.pop("DAYMARK_PG_ADMIN",None)
        env.pop("DAYMARK_TEST_ADMIN",None)
        if cls.pg:
            env["DAYMARK_POSTGRES"]=cls.pg
        cls.server=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--port",str(port),"--log-level","error"],
            env=dict(env,DAYMARK_DB=str(database),DAYMARK_SMTP_MODE="local",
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
        # Independent tests share loopback and otherwise exhaust the per-IP
        # login budget. Keep the real limits intact within each test.
        import hashlib
        bucket=hashlib.sha256(b"ip:127.0.0.1").hexdigest()
        if self.pg:
            import postgres
            with postgres.connect(self.pg) as conn:
                conn.execute("DELETE FROM auth_limit WHERE bucket=%s",(bucket,))
        else:
            import sqlite3
            with sqlite3.connect(self.database) as db:
                db.execute("DELETE FROM auth_limit WHERE bucket=?",(bucket,))
            db.close()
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

    def test_auth_limit(self):
        for i in range(8):
            self.call("limited","recover",dict(email="limit@example.test",code="bad"),400)
        self.call("limited","recover",dict(email="limit@example.test",code="bad"),429)
        self.call("limited","recover",dict(email="independent@example.test",code="bad"),400)

    def test_workspace_admin(self):
        operator=self.start("platform")
        target=self.start("customer")
        target_id=self.call("customer","state")["cfg"]["id"]
        previous=self.call("customer","invite")["code"]
        self.call("customer","save",dict(name="Private",email="private@example.test"))
        change=dict(org=target_id,suspended=True,current=operator["password"])
        self.call("customer","workspaceAccess",change,403)
        self.designate(operator["email"])
        self.call("platform","workspaceAccess",dict(change,current="wrong"),403)
        self.call("platform","workspaceAccess",dict(change,org=self.call("platform","state")["cfg"]["id"]),403)
        panel=self.call("platform","workspaceAccess",change)
        self.assertNotIn("private@example.test",str(panel))
        self.assertEqual(panel["events"][0]["target"],target_id)
        self.call("platform","workspaceAccess",change,409)
        self.call("customer","state",status=401)
        self.call("customer","login",target,403)
        self.call("platform","workspaceAccess",dict(change,suspended=False))
        self.call("latejoin","join",dict(target,code=previous,email="latejoin@example.test"),400)
        self.call("customer","login",target)
        self.assertEqual(len(self.call("customer","state")["records"]),1)

    def designate(self, email):
        subprocess.run([sys.executable,"operations.py","--db",str(self.database),"designate",email],
                       env=self.admin_env(), check=True)

    @classmethod
    def admin_env(cls):
        env=os.environ.copy()
        for key in ("DAYMARK_POSTGRES","DAYMARK_PG_ADMIN","DAYMARK_HTTPS_HOST"):
            env.pop(key,None)
        if cls.pg:
            env["DAYMARK_PG_ADMIN"]=os.environ["DAYMARK_TEST_ADMIN"]
        return env

    def test_postgres_scope(self):
        if not self.pg:
            self.skipTest("PostgreSQL only")
        import postgres
        self.start("scope1")
        self.start("scope2")
        for key in ("scope1","scope2"):
            self.call(key,"save",dict(name=key,email="same@example.test"))
        first=self.call("scope1","state")
        second=self.call("scope2","state")
        with postgres.connect(self.pg) as conn:
            db=postgres.Database(conn)
            self.assertEqual(db.execute("SELECT * FROM deal").fetchall(),[])
            db.scope(first["cfg"]["id"],first["me"])
            self.assertEqual(db.execute("SELECT * FROM lead").fetchall(),[])
            self.assertEqual(len(db.execute("SELECT * FROM lead_config").fetchall()),1)
            with self.assertRaises(postgres.psycopg.errors.InsufficientPrivilege), conn.transaction():
                db.execute("INSERT INTO lead(org,contact,kind,data) VALUES(?,?,?,?)",
                           (second["cfg"]["id"],second["records"][0]["contactId"],"other","{}"))
            self.assertEqual(db.execute("SELECT name FROM contact").fetchall(),[{"name":"scope1"}])
            with self.assertRaises(postgres.psycopg.errors.InsufficientPrivilege), conn.transaction():
                db.execute("INSERT INTO company(org,name,normalized) VALUES(?,?,?)",
                           (second["cfg"]["id"],"Other","other"))
            with self.assertRaises(postgres.psycopg.errors.ForeignKeyViolation), conn.transaction():
                db.execute("INSERT INTO deal(org,contact,data) VALUES(?,?,?)",
                           (first["cfg"]["id"],second["records"][0]["contactId"],"{}"))
            conn.commit()
            self.assertEqual(db.execute("SELECT * FROM deal").fetchall(),[])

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

    def test_industry_onboarding(self):
        account=dict(email="property@example.test",password="only-a-test",name="Owner",org="Homes")
        self.call("homes","start",account)
        pending=self.call("homes","state")
        self.assertTrue(pending["onboarding"])
        self.call("homes","invite",status=409)
        self.call("homes","logout")
        self.call("homes","login",account)
        self.assertTrue(self.call("homes","state")["onboarding"])
        self.call("homes","chooseIndustry",dict(template="Unknown"),400)
        self.call("homes","chooseIndustry",dict(template="Custom business",industry="  "),400)
        self.call("marine","start",dict(account,email="marine@example.test",org="Boats"))
        other=self.call("marine","state")
        self.call("homes","chooseIndustry",dict(template="Real estate",org=other["cfg"]["id"]))
        self.assertTrue(self.call("marine","state")["onboarding"])
        self.call("marine","chooseIndustry",dict(template="Custom business",industry="Marine repair"))
        self.assertEqual(self.call("marine","state")["cfg"]["industry"],"Marine repair")
        self.call("homes","chooseIndustry",dict(template="Consulting"),409)
        state=self.call("homes","state")
        self.assertEqual(state["stages"],["New","Viewing","Offer","Won","Lost"])
        self.assertEqual(state["cfg"]["field"],"Property type")
        self.call("homes","save",dict(name="Buyer",email="buyer@example.test",stage="Viewing"))
        self.assertFalse(self.call("marine","state")["records"])
        code=self.call("homes","invite")["code"]
        self.call("agent","join",dict(account,email="agent@example.test",code=code,template="Consulting"))
        self.assertEqual(self.call("agent","state")["cfg"]["industry"],"Real estate")
        self.call("agent","chooseIndustry",dict(template="Consulting"),403)
        self.call("agent","settings",dict(self.settings_body("homes"),industry="Consulting"),403)
        self.call("homes","settings",dict(self.settings_body("homes"),industry="Property management"))
        self.call("homes","logout")
        self.call("homes","login",account)
        updated=self.call("homes","state")
        self.assertEqual(updated["cfg"]["industry"],"Property management")
        self.assertEqual(updated["records"][0]["stage"],"Viewing")
        self.assertEqual(self.call("agent","state")["cfg"]["industry"],"Property management")

    def test_existing_workspace_industry(self):
        import sqlite3
        self.start("existing")
        self.call("existing","save",dict(name="Client",email="client@example.test",stage="Proposal"))
        before=self.call("existing","state")
        if self.pg:
            import postgres
            with postgres.connect(self.pg) as db:
                db.execute("UPDATE org SET industry=NULL WHERE id=%s", (before["cfg"]["id"],))
        else:
            with sqlite3.connect(self.database) as db:
                db.execute("UPDATE org SET industry=NULL WHERE id=?", (before["cfg"]["id"],))
            db.close()
        self.assertTrue(self.call("existing","state")["onboarding"])
        self.call("existing","chooseIndustry",dict(template="Education"))
        after=self.call("existing","state")
        self.assertEqual(after["cfg"]["industry"],"Education")
        self.assertEqual(after["records"],before["records"])
        self.assertEqual(after["stages"],before["stages"])
        self.assertEqual(after["cfg"]["field"],before["cfg"]["field"])

    def test_industry_modules(self):
        account=dict(email="listing@example.test",password="only-a-test",name="Owner",org="Homes")
        self.call("listing","start",account)
        catalog=self.call("listing","state")["catalog"]
        self.assertEqual(len(catalog),27)
        self.assertTrue(all(len(names)>=3 for names in catalog.values()))
        self.call("listing","chooseIndustry",dict(template="Real estate",selectedModules=["Orders"]),400)
        self.call("listing","chooseIndustry",dict(template="Real estate",selectedModules=["Properties"]))
        state=self.call("listing","state")
        self.assertEqual([m["name"] for m in state["modules"] if m["enabled"]],["Properties"])
        m=state["modules"][0]
        self.call("listing","save",dict(name="Landlord",email="landlord@example.test"))
        cid=self.call("listing","state")["records"][0]["contactId"]
        record=dict(module=m["key"],revision=state["moduleRevision"],name="Park road",status="Available",
                    values={"f2":"95000.00"},contact=cid)
        self.call("listing","saveModuleItem",dict(record,values={"f2":"NaN"}),400)
        self.call("listing","saveModuleItem",dict(record,status="Whatever"),400)
        self.call("listing","saveModuleItem",dict(record,values={"unknown":"1"}),400)
        item=self.call("listing","saveModuleItem",record)["id"]
        edit=dict(record,id=item,version=1,status="Sold")
        self.call("listing","saveModuleItem",edit)
        self.call("listing","saveModuleItem",edit,409)
        self.call("listing","deleteModuleItem",edit,409)
        self.call("apartments","start",dict(account,email="apartments@example.test"))
        self.call("apartments","state")
        self.call("apartments","chooseIndustry",dict(template="Real estate"))
        self.assertFalse(self.call("apartments","state")["modules"][0]["items"])
        self.call("apartments","saveModuleItem",edit,404)
        self.call("apartments","deleteModuleItem",edit,404)
        self.call("apartments","saveModuleItem",record,400)
        config=dict(m,module=m["key"],revision=state["moduleRevision"])
        self.call("listing","saveModule",dict(config,fields=[]),400)
        self.call("listing","saveModule",dict(config,stages=["Listed"]),400)
        self.call("listing","saveModule",dict(config,enabled=False))
        self.call("listing","saveModule",config,409)
        self.call("listing","saveModuleItem",dict(record,revision=2),403)
        self.call("listing","saveModule",dict(config,revision=2,enabled=True))
        saved=self.call("listing","state")["modules"][0]["items"][0]
        self.assertEqual(saved["values"]["f2"],"95000.00")
        self.call("listing","deleteModuleItem",dict(edit,version=2,revision=3))
        self.assertFalse(self.call("listing","state")["modules"][0]["items"])

    def test_module_permissions(self):
        self.start("builder")
        field=dict(label="Visit",type="date",required=True)
        body=dict(revision=0,name="Inspections",fields=[field],enabled=True,stages=["Booked","Done"],
                  access=dict(Manager="edit",Member="view",Viewer="none"))
        self.call("builder","saveModule",dict(body,name="Settings"),400)
        self.call("builder","saveModule",dict(body,fields=[field,field]),400)
        self.call("builder","saveModule",dict(body,access=dict(body["access"],Viewer="edit")),400)
        key=self.call("builder","saveModule",body)["key"]
        self.call("builder","moveModule",dict(module=key,revision=1,delta=-1))
        m=self.call("builder","state")["modules"][-2]
        self.assertEqual(m["key"],key)
        f=m["fields"][0]["key"]
        record=dict(module=key,revision=2,name="Equipment",status="Booked",values={f:"2027-02-14"})
        self.call("builder","saveModuleItem",dict(record,values={}),400)
        self.call("builder","saveModuleItem",dict(record,values={f:"2027-02-30"}),400)
        item=self.call("builder","saveModuleItem",record)["id"]
        for role in ("Manager","Member","Viewer"):
            code=self.call("builder","invite",dict(role=role))["code"]
            self.call(role,"join",dict(name=role,email=role+"@module.test",code=code,password="only-a-test"))
            panel=self.call(role,"state")
            self.assertEqual(any(n["key"]==key for n in panel["modules"]),role!="Viewer")
            if role=="Viewer":
                self.assertNotIn("Equipment",str(panel))
            self.call(role,"saveModule",dict(body,revision=2),403)
            self.call(role,"saveModuleItem",record,200 if role=="Manager" else 403)
            self.call(role,"deleteModuleItem",dict(record,id=item,version=1),403)
        self.call("builder","settings",dict(self.settings_body("builder"),currency="PKR"),400)
        self.call("builder","settings",dict(self.settings_body("builder"),industry="Healthcare"))
        after=self.call("builder","state")["modules"]
        self.assertTrue(any(n["name"]=="Appointments" and not n["enabled"] for n in after))
        self.assertEqual(len(next(n for n in after if n["key"]==key)["items"]),2)

    def test_lead_workflows(self):
        self.start("flow-other")
        self.call("flow","start",dict(email="flow@example.test",name="Flow",org="Homes",
                                      password="only-a-test",template="Real estate"))
        s=self.call("flow","state")
        code=self.call("flow","invite",dict(role="Member"))["code"]
        self.call("flow-agent","join",dict(code=code,email="flow-agent@example.test",name="Agent",password="only-a-test"))
        agent=self.call("flow-agent","state")["me"]
        key=s["leadTypes"][0]["key"]
        rule=dict(kind=key,revision=0,leadRevision=s["leadRevision"],name="Route buyer",trigger="created",
                  match="all",conditions=[dict(field="f2",op="gte",value="5000"),dict(field="source",op="eq",value="Website")],
                  yes=dict(priority="High",assign=str(agent),notify="assignee",message="Call buyer",next="Call now",days=0),
                  no=dict(priority="Low"),enabled=True)
        self.call("flow-agent","saveFlow",rule,403)
        self.call("flow-other","saveFlow",rule,400)
        self.call("flow","saveFlow",dict(rule,yes={"assign":"999999"}),400)
        self.call("flow","saveFlow",rule)
        self.call("flow","saveFlow",rule,409)
        self.call("flow","automation",dict(lead=2,rules=[],revision=0))
        form=dict(kind=key,revision=s["leadRevision"],email="flowlead@example.test",name="Test",title="Buyer",
                  source="Website",stage="New",values=dict(f2="5000.00"))
        lid=self.call("flow","saveLead",form)["id"]
        r=self.call("flow","state")["leads"][0]
        self.assertEqual((r["priority"],r["owner"],r["next"]),("High",agent,"Call now"))
        member=self.call("flow-agent","state")
        self.assertNotIn("flows",member["automation"])
        alert,=member["inbox"]["alerts"]
        self.assertEqual(alert["lead"],lid)
        self.call("flow","dismissAlert",alert)
        self.assertEqual(self.call("flow-agent","reminders")["alerts"],[alert])
        self.call("flow-agent","dismissAlert",alert)
        self.assertFalse(self.call("flow-agent","reminders")["alerts"])
        self.call("flow","saveLead",dict(form,email="flowlow@example.test",values={"f2":"500"}))
        state=self.call("flow","state")
        self.assertEqual(state["leads"][0]["priority"],"Low")
        self.assertEqual([x["status"] for x in state["automation"]["runs"]],["Else","Then"])
        rid=state["automation"]["flows"][0]["key"]
        self.call("flow-other","deleteFlow",dict(key=rid,revision=0),404)
        self.call("flow","toggleFlow",dict(key=rid,revision=1))
        self.call("flow","saveLead",dict(form,email="paused@example.test"))
        self.assertEqual(self.call("flow","state")["leads"][0]["priority"],"Normal")
        self.call("flow","toggleFlow",dict(key=rid,revision=2))
        self.call("flow","changeAccess",dict(member=agent,previous="Member",previousGrants=[],role="Viewer"))
        self.call("flow","saveLead",dict(form,email="failed@example.test"))
        state=self.call("flow","state")
        self.assertEqual(state["automation"]["runs"][0]["status"],"Failed")
        self.assertEqual(state["leads"][0]["priority"],"Normal")
        self.call("flow","deleteFlow",dict(key=rid,revision=3))
        self.assertFalse(self.call("flow","state")["automation"]["flows"])

    def test_idle_lead_workflow(self):
        import lead_flows
        import sqlite3
        self.start("idle")
        state=self.call("idle","state")
        org=state["cfg"]["id"]
        t=state["leadTypes"][0]
        self.call("idle","saveFlow",dict(kind=t["key"],revision=0,leadRevision=state["leadRevision"],
            name="Check idle",trigger="idle",minutes=5,match="all",conditions=[],
            yes=dict(notify="owner",message="Check status"),enabled=True))
        form=dict(kind=t["key"],revision=state["leadRevision"],stage="New",source="Website",
                  title="Inactivity",email="idle@example.test",name="Test")
        lid=self.call("idle","saveLead",form)["id"]
        activity=self.call("idle","state")["leads"][0]["activityAt"]
        def tick(seconds):
            if self.pg:
                import postgres
                with postgres.connect(self.pg) as conn:
                    db=postgres.Database(conn)
                    db.scope(org,state["me"])
                    lead_flows.tick(db,state["cfg"],activity+seconds)
            else:
                db=sqlite3.connect(self.database)
                db.row_factory=sqlite3.Row
                with db:
                    lead_flows.tick(db,state["cfg"],activity+seconds)
                db.close()
            return self.call("idle","state")["inbox"]["alerts"]
        self.assertEqual(len(tick(299)),0)
        self.assertEqual(len(tick(301)),1)
        self.assertEqual(len(tick(600)),1)
        self.call("idle","saveLead",dict(form,id=lid,version=1),409)
        self.call("idle","leadNote",dict(form,id=lid,version=2,medium="Call",note="Reached"))
        self.assertEqual(len(tick(700)),2)
        self.call("idle","saveLead",dict(form,id=lid,version=4,stage="Lost"))
        self.assertEqual(len(tick(900)),2)

    def test_lead_engine(self):
        account=dict(email="homes-lead@example.test",name="Sam",org="Homes",password="only-a-test",template="Real estate")
        self.call("agency","start",account)
        s=self.call("agency","state")
        buyer,seller,tenant,*_=s["leadTypes"]
        self.assertEqual(buyer["name"],"Buyer")
        form=dict(kind=buyer["key"],name="Amir",email="AMIR@example.test",title="Purchase",
                  stage="New",source="Website",revision=s["leadRevision"],values={"f4":"Financing"})
        self.call("agency","saveLead",form,400)
        form["values"]["f5"]="11000"
        lead=self.call("agency","saveLead",form)["id"]
        s=self.call("agency","state")
        r=s["leads"][0]
        self.assertEqual(r["score"],40)
        self.assertEqual(r["owner"],s["me"])
        self.assertTrue(r["due"])
        self.assertEqual(s["records"],[])
        rental=dict(form,kind=tenant["key"],title="Rental",values={"f1":"500"})
        self.call("agency","saveLead",rental,409)
        cid=r["contactId"]
        self.call("agency","saveLead",dict(rental,contactId=cid))
        self.call("agency","saveLead",dict(form,id=lead,version=1,stage="Viewing",values={"f4":"Cash","f5":"900"}))
        self.call("agency","saveLead",dict(form,id=lead,version=1),409)
        pair=self.call("agency","state")["leads"]
        self.assertEqual([x["contactId"] for x in pair],[cid,cid])
        self.assertEqual(pair[0]["stage"],"New")
        self.assertNotIn("f5",pair[1]["values"])
        convert=dict(kind=buyer["key"],id=lead,revision=s["leadRevision"],version=2)
        self.call("agency","convertLead",convert)
        self.call("agency","convertLead",convert,409)
        self.call("agency","convertLead",dict(convert,version=3),409)
        sale=self.call("agency","state")
        self.assertEqual(len(sale["records"]),1)
        self.assertEqual(sale["records"][0]["contactId"],cid)
        self.assertEqual(sale["records"][0]["title"],"Purchase")
        self.assertEqual(sale["leads"][0]["stage"],"New")
        listing=self.call("agency","saveLead",dict(form,kind=seller["key"],contactId=cid,title="Sale",
                    values={"f0":"Park Road"}))["id"]
        payload=dict(convert,kind=seller["key"],id=listing,version=1,moduleRevision=s["moduleRevision"])
        self.call("agency","convertLead",dict(payload,destination={"f2":"bad"}),400)
        self.call("agency","convertLead",dict(payload,destination={"f0":"Park Road"}))
        prop=self.call("agency","state")["modules"][0]["items"][0]
        self.assertEqual(prop["contact"],cid)
        self.assertEqual(prop["values"]["f0"],"Park Road")
        self.assertEqual(len(self.call("agency","state")["records"]),1)

    def test_lead_access_and_rules(self):
        self.start("routing")
        for role in ("Member","Viewer"):
            code=self.call("routing","invite",dict(role=role))["code"]
            self.call(role,"join",dict(code=code,email=role+"@route.test",name=role,password="only-a-test"))
            self.call(role,"state")
        s=self.call("routing","state")
        spec=dict(key="fA",label="Plan",type="choice",options=["Pro","Basic"],points=70,required=True,match="Pro")
        body=dict(name="Trial",pipeline="Demo pipeline",fields=[spec],stages=["Received","Demo"],
                  sources=["Online"],threshold=70,route="rotate",target="deal",days=2,step="Call",revision=s["leadRevision"])
        self.call("Member","saveLeadType",body,403)
        self.call("routing","saveLeadType",dict(body,stages=["Converted"]),400)
        key=self.call("routing","saveLeadType",body)["key"]
        self.call("routing","saveLeadType",body,409)
        form=dict(revision=body["revision"]+1,kind=key,stage="Received",source="Online",name="Chris",
                  email="demo@route.test",title="Demo",values={"fA":"Basic"})
        self.call("Viewer","saveLead",form,403)
        self.call("Member","saveLead",dict(form,values={"fA":"Typo"}),400)
        lid=self.call("Member","saveLead",form)["id"]
        self.call("routing","saveLead",dict(form,email="demo2@route.test"))
        state=self.call("routing","state")
        self.assertEqual({r["owner"] for r in state["leads"]},{s["me"],self.ids["Member"]})
        self.assertEqual(state["leads"][0]["next"],"Call")
        self.assertFalse(state["leads"][0]["qualified"])
        self.call("Member","convertLead",dict(form,id=lid,version=1),400)
        self.call("Member","leadNote",dict(form,id=lid,version=1,medium="Call",note="Follow up"))
        self.assertEqual(len(self.call("routing","state")["leads"][1]["events"]),2)
        self.call("routing","saveLeadType",dict(body,kind=key,revision=form["revision"],fields=[],threshold=0),400)
        self.start("unrelated-leads")
        other=self.call("unrelated-leads","state")
        self.assertEqual(other["leads"],[])
        self.call("unrelated-leads","saveLead",dict(form,id=lid,revision=other["leadRevision"],
                  kind=other["leadTypes"][0]["key"],version=2),404)
        self.call("routing","saveLead",dict(form,owner=other["me"],email="other@route.test"),400)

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
        if not self.pg:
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

    def test_shared_inbox(self):
        self.start("shared")
        self.start("separate-inbox")
        s=self.call("shared","state")
        code=self.call("shared","invite",dict(role="Member"))["code"]
        self.call("helper","join",dict(name="Helper",email="helper@example.test",password="only-a-test",code=code))
        helper=self.call("helper","state")["me"]
        form=dict(contact=0,address="+15550001111",channel="WhatsApp")
        tid=self.call("shared","chatStart",form)["thread"]
        self.assertEqual(self.call("shared","chatStart",form)["thread"],tid)
        key=dict(thread=tid,version=1)
        self.call("separate-inbox","chatLog",key,404)
        self.assertEqual(self.call("separate-inbox","chatList",key)["messages"],[])
        self.call("helper","chatTemplate",{},403)
        self.call("helper","chatSend",key,403)
        self.call("shared","chatSend",dict(key,confirm=True,channel="WhatsApp",recipient=form["address"],body="Test"),409)
        self.call("shared","chatLog",dict(key,body="Call back",kind="Internal note",mention=helper))
        self.call("shared","chatLog",dict(key,body="Stale",kind="Call"),409)
        self.call("shared","chatSeen",key)
        self.assertEqual(self.call("helper","chatList")["items"][0]["mentions"],1)
        self.assertEqual(self.call("helper","reminders")["chats"][0]["thread"],tid)
        self.call("helper","chatSeen",key)
        self.assertEqual(self.call("helper","chatList")["items"][0]["mentions"],0)
        self.call("shared","chatUpdate",dict(key,version=2,contact=0,assigned=self.ids["separate-inbox"],status="Waiting"),400)
        self.call("shared","chatUpdate",dict(key,version=2,contact=0,assigned=helper,status="Waiting"))
        self.call("shared","chatPlan",dict(key,version=3,steps=[dict(days=1,body="Hi")]))
        self.call("helper","chatLog",dict(key,version=4,kind="Incoming",body="Please call"))
        item=self.call("shared","chatList")["items"][0]
        self.assertEqual((item["status"],item["plan"]),("Open",[]))
        lead=s["leadTypes"][0]
        self.call("shared","saveFlow",dict(kind=lead["key"],revision=0,leadRevision=s["leadRevision"],
            name="Prioritize new leads",trigger="created",match="all",conditions=[],yes=dict(priority="High"),enabled=True))
        self.call("helper","saveLead",dict(kind=lead["key"],revision=s["leadRevision"],title="Inbox lead",
            stage="New",source="WhatsApp",name="Test",email="chat@example.test",chatThread=tid,chatVersion=item["version"]))
        record=self.call("shared","state")["leads"][0]
        self.assertEqual(record["priority"],"High")
        self.assertEqual(self.call("shared","chatList")["items"][0]["contact"],record["contactId"])

    def test_message_adapters(self):
        import channels, hmac, base64, hashlib
        from unittest.mock import patch
        from fastapi import HTTPException
        from urllib.parse import urlencode
        c=dict(app_secret="fixture",verify="test",version="v22.0",whatsapp_id="123",whatsapp_token="test",
               facebook_id="25",facebook_token="test",instagram_id="45",instagram_token="test",
               sid="AC"+"0"*32,auth="fixture",sms_from="+15550000001")
        for event,channel in [("page","Facebook"),("instagram","Instagram")]:
            identity=c[channel.lower()+"_id"]
            item=dict(message=dict(mid="mid1",text="Hello"),sender=dict(id="10"),recipient=dict(id=identity))
            raw=json.dumps(dict(object=event,entry=[dict(id=identity,messaging=[item])])).encode()
            sig="sha256="+hmac.new(b"fixture",raw,hashlib.sha256).hexdigest()
            self.assertEqual(channels.meta_events(c,raw,sig),[(channel,"10","mid1","Hello")])
            self.assertEqual(channels.meta_events(dict(c,**{channel.lower()+"_id":"888"}),raw,sig),[])
            with self.assertRaises(HTTPException):
                channels.meta_events(c,raw,"wrong")
        value=dict(metadata={"phone_number_id":"123"},messages=[{"from":"15551112222","id":"mid","text":{"body":"Hi"}}])
        raw=json.dumps(dict(object="whatsapp_business_account",entry=[dict(changes=[dict(value=value)])])).encode()
        sig="sha256="+hmac.new(b"fixture",raw,hashlib.sha256).hexdigest()
        self.assertEqual(channels.meta_events(c,raw,sig),[("WhatsApp","+15551112222","mid","Hi")])
        url="https://example.test/hooks/1/sms"
        params=dict(From="+15555551111",To=c["sms_from"],AccountSid=c["sid"],MessageSid="key",Body="Hello")
        signed=url+"".join(k+params[k] for k in sorted(params))
        sig=base64.b64encode(hmac.new(b"fixture",signed.encode(),hashlib.sha1).digest()).decode()
        self.assertEqual(channels.sms_events(c,urlencode(params).encode(),url,sig)[0][3],"Hello")
        with self.assertRaises(HTTPException):
            channels.sms_events(c,urlencode(params).encode(),url+"x",sig)
        with patch("channels.http.client.HTTPSConnection") as connect:
            response=connect.return_value.getresponse.return_value
            for channel in ("SMS","Facebook","Instagram","WhatsApp"):
                response.status=200
                self.assertEqual(channels.send(c,channel,"12345","Hi"),"Accepted")
                response.status=403
                self.assertEqual(channels.send(c,channel,"12345","Hi"),"Failed")
        with patch("channels.imaplib.IMAP4_SSL") as connect:
            box=connect.return_value.__enter__.return_value
            box.select.return_value=("OK",[b"1"])
            box.fetch.return_value=("OK",[(b"1",b"From: hello@example.test\r\nSubject: Demo\r\n\r\nHi")])
            self.assertEqual(channels.fetch_mail(dict(provider="Gmail",mailbox="test@example.test",oauth="test"))[0][3],"Demo\nHi")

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
        tid=self.call("mailer","chatStart",dict(channel="Email",address=contact["email"],contact=cid))["thread"]
        self.assertEqual(self.call("mailer","chatList")["messages"],[])
        shared=dict(thread=tid,channel="Email",recipient=contact["email"],body="Team reply",subject="Shared",
                    confirm=True,sender="sales@example.test",version=1)
        self.call("mailer","chatSend",dict(shared,confirm=False),400)
        self.assertEqual(self.call("mailer","chatSend",shared)["status"],"Accepted")
        self.call("mailer","chatSend",shared,409)
        self.assertEqual(self.call("mailer","chatList")["items"][0]["status"],"Waiting")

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
        if self.pg:
            self.skipTest("SQLite backup only")
        import operations, sqlite3, contextlib
        self.start("operator")
        self.call("operator","backupNow",status=403)
        self.call("operator","save",dict(name="Test",email="buyer@example.test"))
        def manage(action):
            subprocess.run([sys.executable,"operations.py","--db",str(self.database),action,
                            "operator@example.com"],env=self.admin_env(),check=True,stdout=subprocess.PIPE)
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
