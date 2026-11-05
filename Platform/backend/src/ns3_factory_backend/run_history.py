"""Durable control-plane history. Never resumes a simulation or estimates results."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class RunHistory:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, body TEXT NOT NULL, sha256 TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS deleted_groups (id TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def load(self):
        with self.connect() as db:
            rows = db.execute("SELECT id, body, sha256 FROM runs").fetchall()
        records = []
        for identity, body, sha in rows:
            value = json.loads(body)
            if hashlib.sha256(body.encode()).hexdigest() != sha or value['command']['run_id'] != identity:
                raise ValueError("Run history identity or checksum is invalid")
            records.append(value)
        return sorted(records, key=lambda r: r['catalog_sequence'])

    def next_sequence(self):
        with self.connect() as db:
            row = db.execute("SELECT value FROM counters WHERE name='sequence'").fetchone()
        return (row[0] if row else 0) + 1

    def save_many(self, records):
        with self.connect() as db:
            for value in records:
                body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
                db.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?)",
                           (value['command']['run_id'], body, hashlib.sha256(body.encode()).hexdigest()))
                db.execute("INSERT INTO counters VALUES ('sequence', ?) ON CONFLICT(name) DO UPDATE SET value=MAX(value, excluded.value)",
                           (value['catalog_sequence'],))

    def deleted_groups(self):
        with self.connect() as db:
            return {row[0] for row in db.execute("SELECT id FROM deleted_groups")}

    def delete(self, run_ids, group_ids=()):
        # One transaction: a rejected batch never partially removes its records.
        with self.connect() as db:
            db.executemany("DELETE FROM runs WHERE id=?", [(v,) for v in run_ids])
            db.executemany("INSERT OR IGNORE INTO deleted_groups VALUES (?)", [(v,) for v in group_ids])
        # Release SQLite pages after explicit cleanup instead of retaining a
        # permanently growing high-water mark. The delete is already committed.
        try:
            with self.connect() as db:
                db.execute("VACUUM")
        except sqlite3.Error:
            pass
