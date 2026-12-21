"""PostgreSQL runtime and one-time, transactional installation/import."""
import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

TABLES = ("org", "member", "company", "contact", "deal", "customer_event", "log",
          "workspace_settings", "automation", "reminder_mute", "outgoing", "sales_document",
          "invoice", "admin_event", "module_config", "module_item", "lead_config", "lead", "conversation", "chat_message", "chat_template")


def connect(dsn):
    return psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5,
                           options="-c search_path=daymark,pg_catalog -c timezone=UTC -c lock_timeout=10s")


class Database:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, query, params=()):
        return self.conn.execute(query.replace("?", "%s"), params)

    def commit(self):
        self.conn.commit()

    def scope(self, org, member):
        self.execute("SELECT set_config('daymark.org',?,true), set_config('daymark.member',?,true)",
                     (str(org), str(member)))


def verify_runtime(dsn):
    with connect(dsn) as db:
        row = db.execute("""SELECT current_user AS role, row_security_active('daymark.deal') AS scoped,
            has_table_privilege('daymark.operator','INSERT') AS grantable""").fetchone()
        if row["role"] != "daymark_app" or not row["scoped"] or row["grantable"]:
            raise RuntimeError("Use the restricted daymark_app role with row security enabled.")


def import_sqlite(db, source):
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro", uri=True)) as old:
        old.execute("BEGIN")
        if old.execute("PRAGMA integrity_check").fetchone()!=("ok",) or old.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity check failed")
        tables = {r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in TABLES:
            if name in ("admin_event", "module_config", "module_item", "lead_config", "lead", "conversation", "chat_message", "chat_template") and name not in tables:
                continue
            rows = old.execute("SELECT * FROM "+name)
            columns = [c[0] for c in rows.description]
            table = sql.Identifier(name)
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                table, sql.SQL(",").join(map(sql.Identifier, columns)),
                sql.SQL(",").join(sql.Placeholder() for _ in columns))
            with db.cursor() as cur:
                cur.executemany(statement, rows)
            total = db.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(table)).fetchone()["n"]
            if total != old.execute("SELECT count(*) FROM "+name).fetchone()[0]:
                raise ValueError("Row count mismatch in "+name)
            if "id" in columns:
                high = old.execute("SELECT coalesce(max(id),0) FROM "+name).fetchone()[0]
                seq = old.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (name,)).fetchone()
                db.execute("SELECT setval(pg_get_serial_sequence(%s,'id'),%s,false)",
                           (name, max(high, seq[0] if seq else 0)+1))
            print(name, total)
        db.execute("UPDATE outgoing SET status='Unknown' WHERE status='Sending'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-sqlite", type=Path)
    args = parser.parse_args()
    with connect(os.environ["DAYMARK_PG_ADMIN"]) as db:
        db.execute(Path(__file__).with_suffix(".sql").read_text())
        db.execute(Path(__file__).with_name("modules.sql").read_text())
        db.execute(Path(__file__).with_name("leads.sql").read_text())
        db.execute(Path(__file__).with_name("inbox.sql").read_text())
        if args.from_sqlite:
            import_sqlite(db, args.from_sqlite)
    print("Installed Daymark. Designate an owner separately for installation administration.")
