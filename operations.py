"""Installation administration and verified SQLite recovery."""
import argparse
import asyncio
import contextlib
import datetime as dt
import logging
import os
from pathlib import Path
import sqlite3
import tempfile
import threading

LOCK=threading.Lock()
REQUIRED={"member","session","org","deal","contact","company","recovery","invitation","sales_document","invoice"}
LOGGER=logging.getLogger("daymark.backup")


def setup(db):
    if "suspended" not in {row[1] for row in db.execute("PRAGMA table_info(org)")}:
        db.execute("ALTER TABLE org ADD COLUMN suspended INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS admin_event(id INTEGER PRIMARY KEY,
               actor INTEGER NOT NULL, target INTEGER NOT NULL, action TEXT NOT NULL,
               at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE TABLE IF NOT EXISTS auth_limit(bucket TEXT PRIMARY KEY, expires INTEGER, hits INTEGER)")
    db.execute("CREATE INDEX IF NOT EXISTS auth_expiry ON auth_limit(expires)")
    db.execute("CREATE TABLE IF NOT EXISTS operator(member INTEGER PRIMARY KEY REFERENCES member(id))")


def folder(database):
    return database.parent/"private-backups"/database.name


def snapshots(database):
    return sorted(folder(database).glob("daymark-*.sqlite3"),reverse=True)


def verify(db):
    db.execute("PRAGMA trusted_schema=OFF")
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not REQUIRED<=tables or db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Not a consistent Daymark backup.")


def copy_verified(source,destination):
    """Publish only complete files. Never overwrite an existing database."""
    if destination.exists():
        raise FileExistsError("Choose a new destination. Existing databases cannot be overwritten.")
    fd,name=tempfile.mkstemp(dir=destination.parent,prefix=".daymark-")
    os.close(fd)
    try:
        with contextlib.closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as src, \
             contextlib.closing(sqlite3.connect(name)) as target:
            src.backup(target)
            verify(target)
            target.execute("PRAGMA secure_delete=ON")
            for table in ("session","recovery","invitation"):
                target.execute("DELETE FROM "+table)
            if target.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='operator'").fetchone():
                target.execute("DELETE FROM operator")
            target.commit()
            verify(target)
        os.link(name,destination)
    finally:
        Path(name).unlink(missing_ok=True)


def backup(database,manual=False):
    with LOCK:
        base=folder(database)
        base.mkdir(mode=0o700,parents=True,exist_ok=True)
        now=dt.datetime.now()
        stamp=now.strftime("%Y%m%d-%H%M%S-%f")
        if not manual and any(p.name.startswith("daymark-auto-"+stamp[:8]) for p in snapshots(database)):
            return
        kind="manual" if manual else "auto"
        path=base/f"daymark-{kind}-{stamp}.sqlite3"
        copy_verified(database,path)
        if not manual:
            for old in sorted(base.glob("daymark-auto-????????-??????-??????.sqlite3"),reverse=True)[7:]:
                old.unlink()
        return path


async def scheduled(database):
    while True:
        try:
            await asyncio.to_thread(backup,database)
        except (OSError,sqlite3.Error,ValueError):
            LOGGER.exception("Automatic Daymark backup failed. Will retry in 15 minutes.")
        await asyncio.sleep(900)


def change_workspace(db, user, body, check, postgres=False):
    target = body.get("org")
    suspended = body.get("suspended")
    check(type(target) is int and type(suspended) is bool, "Choose a workspace and access status.")
    check(target != user["org"], "You cannot change your own workspace.", 403)
    row = db.execute("SELECT suspended FROM org WHERE id=?"+(" FOR UPDATE" if postgres else ""),
                     (target,)).fetchone()
    check(row, "Workspace not found.", 404)
    check(bool(row["suspended"]) != suspended, "Access changed. Refresh the dashboard.", 409)
    check(not db.execute("""SELECT 1 FROM member m JOIN operator o ON m.id=o.member
                            WHERE m.org=?""",(target,)).fetchone(), "Administrator workspace protected.", 403)
    db.execute("UPDATE org SET suspended=? WHERE id=?", (int(suspended),target))
    if suspended:
        db.execute("DELETE FROM session WHERE member IN (SELECT id FROM member WHERE org=?)",(target,))
        db.execute("DELETE FROM invitation WHERE org=?", (target,))
    db.execute("INSERT INTO admin_event(actor,target,action) VALUES(?,?,?)",
               (user["id"],target,"Suspended" if suspended else "Reactivated"))


def dashboard(db,database):
    counts = "deal_counts" if database is None else "(SELECT org,count(*) AS deals FROM deal GROUP BY org)"
    spaces = [dict(row) for row in db.execute(f"""SELECT o.id,o.name,o.industry,o.suspended,
        (SELECT count(*) FROM member m WHERE m.org=o.id) AS people,
        EXISTS(SELECT 1 FROM member m JOIN operator a ON a.member=m.id WHERE m.org=o.id) AS protected,
        coalesce(c.deals,0) AS deals FROM org o LEFT JOIN {counts} c ON c.org=o.id ORDER BY o.id DESC""")]
    totals = dict(org=len(spaces),member=sum(r["people"] for r in spaces),
                  deal=sum(r["deals"] for r in spaces),
                  session=db.execute("SELECT count(*) AS n FROM session").fetchone()["n"])
    events = [dict(row) for row in db.execute("""SELECT a.at,a.action,m.email AS actor,o.name,a.target
        FROM admin_event a JOIN member m ON m.id=a.actor JOIN org o ON o.id=a.target
        ORDER BY a.id DESC LIMIT 40""")]
    files=sorted(snapshots(database),key=lambda f:f.stat().st_mtime,reverse=True) if database else []
    return dict(totals=totals,spaces=spaces,events=events,postgres=database is None,backups=[
        dict(name=p.name,bytes=p.stat().st_size,at=dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds"))
        for p in files])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path(os.getenv("DAYMARK_DB",Path(__file__).with_name("pilot.sqlite3"))))
    commands=parser.add_subparsers(dest="action",required=True)
    commands.add_parser("backup")
    restore=commands.add_parser("restore")
    restore.add_argument("source",type=Path)
    restore.add_argument("destination",type=Path)
    for action in ("designate","revoke"):
        commands.add_parser(action).add_argument("email")
    args=parser.parse_args()
    if os.getenv("DAYMARK_PG_ADMIN") or os.getenv("DAYMARK_POSTGRES"):
        if args.action not in ("designate","revoke") or not os.getenv("DAYMARK_PG_ADMIN"):
            parser.error("Use DAYMARK_PG_ADMIN for operator changes and PostgreSQL tools for backups.")
        import postgres
        with postgres.connect(os.environ["DAYMARK_PG_ADMIN"]) as db:
            row=db.execute("""SELECT m.id FROM member m JOIN org o ON o.id=m.org
                WHERE m.role='Owner' AND m.email=%s AND o.suspended=0 FOR UPDATE OF o""",
                (args.email.lower(),)).fetchone()
            if not row:
                parser.error("Choose an active workspace owner.")
            query = "INSERT INTO operator VALUES(%s) ON CONFLICT DO NOTHING" if args.action=="designate" else "DELETE FROM operator WHERE member=%s"
            db.execute(query,(row["id"],))
        print("Updated PostgreSQL operator access.")
    elif args.action=="restore":
        copy_verified(args.source,args.destination)
        print("Recovered to",args.destination)
    elif args.action=="backup":
        print(backup(args.db,manual=True))
    else:
        with contextlib.closing(sqlite3.connect(args.db.resolve().as_uri()+"?mode=rw",uri=True)) as db,db:
            setup(db)
            row=db.execute("SELECT id FROM member WHERE role='Owner' AND org IN (SELECT id FROM org WHERE suspended=0) AND email=?",(args.email.lower(),)).fetchone()
            if not row:
                parser.error("Choose an existing owner email.")
            if args.action=="designate":
                db.execute("INSERT OR IGNORE INTO operator VALUES(?)",row)
            else:
                db.execute("DELETE FROM operator WHERE member=?",row)
            print("Updated local operator access.")


if __name__=="__main__":
    main()
