"""Local installation administration and verified SQLite recovery."""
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


def dashboard(db,database):
    totals={table:db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]
            for table in ("org","member","deal","session")}
    spaces=[dict(row) for row in db.execute("""SELECT o.id,o.name,
        (SELECT COUNT(*) FROM member m WHERE m.org=o.id) AS people,
        (SELECT COUNT(*) FROM deal d WHERE d.org=o.id) AS deals
        FROM org o ORDER BY o.id DESC""")]
    files=sorted(snapshots(database),key=lambda f:f.stat().st_mtime,reverse=True)
    return dict(totals=totals,spaces=spaces,backups=[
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
    if args.action=="restore":
        copy_verified(args.source,args.destination)
        print("Recovered to",args.destination)
    elif args.action=="backup":
        print(backup(args.db,manual=True))
    else:
        with contextlib.closing(sqlite3.connect(args.db.resolve().as_uri()+"?mode=rw",uri=True)) as db,db:
            row=db.execute("SELECT id FROM member WHERE role='Owner' AND email=?",(args.email.lower(),)).fetchone()
            if not row:
                parser.error("Choose an existing owner email.")
            setup(db)
            if args.action=="designate":
                db.execute("INSERT OR IGNORE INTO operator VALUES(?)",row)
            else:
                db.execute("DELETE FROM operator WHERE member=?",row)
            print("Updated local operator access.")


if __name__=="__main__":
    main()
