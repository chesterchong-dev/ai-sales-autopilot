"""SQLite storage. One file, no server, easy to back up."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

DB_PATH = os.environ.get("MARKETING_DB", os.path.join(os.path.dirname(__file__), "..", "data", "agency.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    website TEXT NOT NULL,
    industry TEXT DEFAULT '',
    audience TEXT DEFAULT '',
    location TEXT DEFAULT '',
    tone TEXT DEFAULT 'professional, friendly',
    competitors TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    score INTEGER NOT NULL,
    pages_crawled INTEGER NOT NULL,
    result_json TEXT NOT NULL,
    ai_summary TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS keywords (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    keyword TEXT NOT NULL,
    cluster TEXT DEFAULT '',
    intent TEXT DEFAULT '',
    difficulty TEXT DEFAULT '',
    priority INTEGER DEFAULT 3,
    content_idea TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS content (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    target_keyword TEXT DEFAULT '',
    body TEXT NOT NULL,
    meta_description TEXT DEFAULT '',
    status TEXT DEFAULT 'draft',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS social_posts (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    text TEXT NOT NULL,
    hashtags TEXT DEFAULT '',
    scheduled_for TEXT DEFAULT '',
    status TEXT DEFAULT 'draft',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'running',
    steps_json TEXT NOT NULL DEFAULT '[]',
    trigger TEXT DEFAULT 'manual',
    created_at TEXT NOT NULL,
    finished_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    period TEXT NOT NULL,
    name TEXT NOT NULL,
    value REAL NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(client_id, period, name)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")


@contextmanager
def conn():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


# columns added after the first release; added to existing databases on startup
CLIENT_COLUMNS = {
    "wp_url": "TEXT DEFAULT ''",
    "wp_user": "TEXT DEFAULT ''",
    "wp_app_password": "TEXT DEFAULT ''",
    "autopilot_monthly": "INTEGER DEFAULT 0",
    "goal": "TEXT DEFAULT ''",
    "budget": "TEXT DEFAULT ''",
}


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        have = {r["name"] for r in c.execute("PRAGMA table_info(clients)")}
        for col, ddl in CLIENT_COLUMNS.items():
            if col not in have:
                c.execute(f"ALTER TABLE clients ADD COLUMN {col} {ddl}")
        # a run can't survive a restart; don't leave it spinning forever
        c.execute("UPDATE runs SET status='interrupted' WHERE status='running'")


def all_rows(sql, *args):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql, *args):
    with conn() as c:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None


def run(sql, *args) -> int:
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def insert(table: str, **fields) -> int:
    fields.setdefault("created_at", now())
    cols = ", ".join(fields)
    qs = ", ".join("?" for _ in fields)
    vals = [json.dumps(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    return run(f"INSERT INTO {table} ({cols}) VALUES ({qs})", *vals)
