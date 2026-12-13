"""Transactional review workflow. A decision and its audit event commit together."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi import HTTPException


@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if url:
        import psycopg

        db = psycopg.connect(url, connect_timeout=5)
    else:
        db = sqlite3.connect(os.getenv("OPS_DB", "ops.sqlite3"), timeout=10)

    def sql(statement, *args):
        return db.execute(statement.replace("?", "%s") if url else statement, args)

    try:
        yield sql
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init():
    with connection() as sql:
        sql("""CREATE TABLE IF NOT EXISTS reports(
        id TEXT PRIMARY KEY, created TEXT NOT NULL, maker TEXT NOT NULL,
        state TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL)""")
        sql("""CREATE TABLE IF NOT EXISTS events(
        report TEXT REFERENCES reports(id),version INTEGER,at_time TEXT NOT NULL,
        actor TEXT NOT NULL, action TEXT NOT NULL,note TEXT NOT NULL,
        PRIMARY KEY(report,version))""")


def now():
    return datetime.now(UTC).isoformat()


def save(maker, body, demo=False):
    key = "demo" if demo else uuid.uuid4().hex
    with connection() as sql:
        ts = now()
        if sql(
            "INSERT INTO reports VALUES(?,?,?,'Pending',1,?) ON CONFLICT(id) DO NOTHING",
            key,
            ts,
            maker,
            json.dumps(body),
        ).rowcount:
            sql(
                "INSERT INTO events VALUES(?,1,?,?,?,?)",
                key,
                ts,
                maker,
                "Submitted",
                "Analysis complete. Review evidence before approval.",
            )
    return key


def recent():
    with connection() as sql:
        rows = sql(
            "SELECT id,created,maker,state,version FROM reports ORDER BY created DESC LIMIT 50"
        ).fetchall()
        return [
            dict(zip(("id", "created", "maker", "state", "version"), r)) for r in rows
        ]


def read(key):
    with connection() as sql:
        row = sql(
            "SELECT created,maker,state,version,body FROM reports WHERE id=?", key
        ).fetchone()
        if not row:
            raise HTTPException(404, "Unknown report")
        created, maker, state, version, body = row
        history = sql(
            "SELECT version,at_time,actor,action,note FROM events WHERE report=? AND version<=? ORDER BY version",
            key,
            version,
        ).fetchall()
    return dict(
        json.loads(body),
        id=key,
        created=created,
        maker=maker,
        state=state,
        version=version,
        history=[
            dict(zip(("version", "time", "actor", "action", "note"), h))
            for h in history
        ],
    )


def decide(key, cmd):
    with connection() as sql:
        row = sql("SELECT maker,state,version FROM reports WHERE id=?", key).fetchone()
        if not row:
            raise HTTPException(404, "Unknown report")
        maker, state, version = row
        stale = HTTPException(409, "The review changed. Refresh the report.")
        if cmd.version != version:
            raise stale
        if state == "Approved":
            raise HTTPException(409, "Approved reports are final.")
        if state == "Returned":
            if cmd.action != "Resubmit" or cmd.actor != maker:
                raise HTTPException(
                    403, "Only the author may add a revision and resubmit."
                )
            target = "Pending"
        else:
            if cmd.actor == maker or cmd.action == "Resubmit":
                raise HTTPException(403, "An independent reviewer is required.")
            target = {"Approve": "Approved", "Return": "Returned"}[cmd.action]
        if (
            sql(
                "UPDATE reports SET version=version+1,state=? WHERE id=? AND version=?",
                target,
                key,
                version,
            ).rowcount
            != 1
        ):
            raise stale
        sql(
            "INSERT INTO events VALUES(?,?,?,?,?,?)",
            key,
            version + 1,
            now(),
            cmd.actor,
            cmd.action,
            cmd.note,
        )
    return read(key)
