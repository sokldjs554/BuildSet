"""Append-only, local, single-workstation review history."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .graph_io import canonical, decode, digest, restore


class StaleRevision(ValueError):
    pass


class RevisionStore:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS revisions(
              id TEXT PRIMARY KEY, parent TEXT REFERENCES revisions(id),
              created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
              label TEXT NOT NULL, payload BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS events(
              seq INTEGER PRIMARY KEY, head TEXT REFERENCES revisions(id),
              action TEXT NOT NULL, at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            """)
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _state(db):
        row = db.execute(
            "SELECT seq,head FROM events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else {"seq": 0, "head": None}

    def history(self):
        with self._db() as db:
            db.execute("BEGIN")
            return dict(
                self._state(db),
                revisions=[
                    dict(r)
                    for r in db.execute(
                        "SELECT id,parent,label,created FROM revisions ORDER BY rowid DESC"
                    )
                ],
                events=[
                    dict(r)
                    for r in db.execute("SELECT * FROM events ORDER BY seq DESC")
                ],
            )

    @staticmethod
    def _read(db, key):
        row = db.execute(
            "SELECT parent,label,payload FROM revisions WHERE id=?", (key,)
        ).fetchone()
        if row is None:
            raise KeyError("unknown revision")
        doc = decode(row["payload"])
        if digest([row["parent"], row["label"], doc]) != key:
            raise ValueError("damaged revision")
        return doc

    def read(self, key):
        with self._db() as db:
            doc = self._read(db, key)
        return doc, restore(doc["graph"])

    def save(self, label, doc, expected_seq):
        if type(label) is not str or not label.strip() or len(label) > 80:
            raise ValueError("invalid review label")
        raw = canonical(doc)
        frozen = decode(raw)
        restore(frozen["graph"])
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            state = self._state(db)
            if type(expected_seq) is not int or state["seq"] != expected_seq:
                raise StaleRevision("review head changed")
            key = digest([state["head"], label, frozen])
            db.execute(
                "INSERT OR IGNORE INTO revisions(id,parent,label,payload) VALUES(?,?,?,?)",
                (key, state["head"], label, raw),
            )
            self._read(db, key)
            db.execute("INSERT INTO events(head,action) VALUES(?, 'save')", (key,))
            return self._state(db)

    def select(self, key, expected_seq):
        """Move the active review pointer. None withdraws it without destroying history."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            if type(expected_seq) is not int or self._state(db)["seq"] != expected_seq:
                raise StaleRevision("review head changed")
            if key is not None:
                restore(self._read(db, key)["graph"])
            db.execute(
                "INSERT INTO events(head,action) VALUES(?,?)",
                (key, "select" if key else "withdraw"),
            )
            return self._state(db)
