#!/usr/bin/env bash
# Start a private, temporary Unix-socket-only cluster. Run as a non-root user.
set -euo pipefail
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-.venv/bin/python}
export PATH="$(pg_config --bindir):$PATH"
unset DAYMARK_POSTGRES DAYMARK_HTTPS_HOST DAYMARK_PG_ADMIN PGSERVICE PGHOSTADDR
dir=$(mktemp -d /tmp/daymark-check-pg.XXXXXXXX)
export PGHOST="$dir" PGPORT=58412 PGUSER="$(id -un)" PGDATABASE=postgres
cleanup() {
  if [[ -f "$dir/db/postmaster.pid" ]]; then
    pg_ctl -D "$dir/db" -m fast stop || return
  fi
  rm -rf -- "$dir"
}
trap cleanup EXIT
initdb -D "$dir/db" --auth-local=trust --auth-host=reject --no-locale -E UTF8 >/dev/null
pg_ctl -D "$dir/db" -o "-k $dir -c listen_addresses='' -p $PGPORT" -l "$dir/log" start
createuser daymark_app
createdb daymark_test
export DAYMARK_DB="$dir/fixture.sqlite3"
"$python_bin" - <<'PY'
import main
with main.connection() as db:
    main.login(db, {}, "demo")
    cfg=dict(db.execute("SELECT * FROM org WHERE id=1").fetchone())
    lead_type=main.leads.config_for(db,cfg)["types"][0]
    import json
    db.execute("INSERT INTO lead(org,contact,kind,data) VALUES(1,1,?,?)",
               (lead_type["key"],json.dumps(dict(title="Migration fixture",stage="New",values={}))))
    db.execute("INSERT INTO operator VALUES(1)")
    db.execute("INSERT INTO recovery VALUES(1,'fixture')")
    db.execute("INSERT INTO invitation(key,org,expires) VALUES('fixture',1,123)")
    db.execute("INSERT INTO sales_document(org,deal,status,data,attachment) VALUES(1,1,'File','{}',?)",(b"abc",))
PY
export DAYMARK_TEST_ADMIN="dbname=daymark_test user=$PGUSER"
export DAYMARK_TEST_POSTGRES="dbname=daymark_test user=daymark_app"
DAYMARK_PG_ADMIN="$DAYMARK_TEST_ADMIN" "$python_bin" postgres.py --from-sqlite "$DAYMARK_DB"
"$python_bin" - <<'PY'
import os, postgres
with postgres.connect(os.environ["DAYMARK_TEST_ADMIN"]) as db:
    for name in ("session","recovery","operator","invitation"):
        assert db.execute("SELECT * FROM "+name).fetchone() is None
    assert db.execute("SELECT count(*) AS n FROM lead_config").fetchone()["n"]==1
    assert db.execute("SELECT count(*) AS n FROM lead").fetchone()["n"]==1
    assert db.execute("SELECT attachment FROM sales_document").fetchone()["attachment"]==b"abc"
    assert db.execute("SELECT count(*) AS n FROM deal").fetchone()["n"]==10
    assert db.execute("SELECT nextval('deal_id_seq') AS n").fetchone()["n"]==11
PY
"$python_bin" -m unittest -v
# Exercise the HTTPS proxy boundary over loopback with an isolated test host.
DAYMARK_HTTPS_HOST=crm.example.test DAYMARK_POSTGRES="$DAYMARK_TEST_POSTGRES" "$python_bin" - <<'PY'
import json, socket, subprocess, sys, time, http.client
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
server=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--port",str(port),"--log-level","error"])
try:
    for i in range(100):
        try:
            socket.create_connection(("127.0.0.1", port),timeout=1).close()
            break
        except OSError:
            time.sleep(.05)
    def submit(action, origin="https://crm.example.test", scheme="https"):
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
        conn.request("POST","/api/"+action,json.dumps(dict(name="Owner",org="Org",email="hosted@example.test",
                     password="only-for-testing")),{"Host":"crm.example.test","X-Forwarded-Proto":scheme,
                     "X-Forwarded-For":"192.0.2.10","Origin":origin,"X-Daymark":"1","Content-Type":"application/json"})
        response=conn.getresponse()
        response.read()
        conn.close()
        return response
    assert submit("start",scheme="http").status==400
    assert submit("start",origin="https://other.example.test").status==403
    assert submit("demo").status==403
    response=submit("start")
    assert response.status==200,response.status
    cookie=response.getheader("set-cookie").lower()
    assert all(value in cookie for value in ("secure","httponly","samesite=strict"))
    print("HTTPS boundary and cookie checks passed")
finally:
    server.terminate()
    server.wait(timeout=5)
PY
