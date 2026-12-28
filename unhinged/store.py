"""SQLite state: overrides, opt-outs, message log, airtime ledger, dedupe."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS optout(who TEXT PRIMARY KEY, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS seen(hash TEXT PRIMARY KEY, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tx(ts REAL NOT NULL, airtime REAL NOT NULL);
CREATE INDEX IF NOT EXISTS tx_ts ON tx(ts);
CREATE TABLE IF NOT EXISTS spoken(id INTEGER PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, ts REAL NOT NULL, dir TEXT NOT NULL, chat TEXT NOT NULL,
  sender TEXT NOT NULL, text TEXT NOT NULL, note TEXT NOT NULL DEFAULT '');
"""
KEEP_MESSAGES = 5000
KEEP_SPOKEN = 400


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None)
        if str(path) != ":memory:":
            os.chmod(path, 0o600)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # -- key/value
    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return default if row is None else json.loads(row[0])

    def set(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (key, json.dumps(value)))

    def delete_prefix(self, prefix):
        self.db.execute("DELETE FROM kv WHERE substr(key,1,?)=?", (len(prefix), prefix))

    # -- opt-outs
    def set_optout(self, who: str, out: bool) -> bool:
        """Returns True if this changed anything."""
        if out:
            cur = self.db.execute("INSERT OR IGNORE INTO optout VALUES(?,?)", (who, time.time()))
        else:
            cur = self.db.execute("DELETE FROM optout WHERE who=?", (who,))
        return cur.rowcount > 0

    def opted_out(self, who: str) -> bool:
        return self.db.execute("SELECT 1 FROM optout WHERE who=?", (who,)).fetchone() is not None

    # -- duplicates (kept a day, so a reconnect cannot replay old messages)
    def first_sight(self, digest: str) -> bool:
        now = time.time()
        self.db.execute("DELETE FROM seen WHERE ts<?", (now - 86400,))
        cur = self.db.execute("INSERT OR IGNORE INTO seen VALUES(?,?)", (digest, now))
        return cur.rowcount > 0

    # -- airtime ledger (on disk, so a crash loop cannot reset the budget)
    def record_tx(self, airtime: float):
        now = time.time()
        self.db.execute("DELETE FROM tx WHERE ts<?", (now - 86400,))
        self.db.execute("INSERT INTO tx VALUES(?,?)", (now, airtime))

    def tx_since(self, seconds: float) -> tuple[int, float]:
        now = time.time()   # rows from the future mean the clock was wrong before; ignore them
        row = self.db.execute("SELECT COUNT(*), COALESCE(SUM(airtime),0) FROM tx WHERE ts>? AND ts<=?",
                              (now - seconds, now + 1)).fetchone()
        return row[0], row[1]

    def last_tx(self) -> float:
        return self.db.execute("SELECT COALESCE(MAX(ts),0) FROM tx WHERE ts<=?", (time.time() + 1,)).fetchone()[0]

    # -- things the bot has already said
    def record_spoken(self, text: str):
        cur = self.db.execute("INSERT INTO spoken(text) VALUES(?)", (text,))
        self.db.execute("DELETE FROM spoken WHERE id<=?", (cur.lastrowid - KEEP_SPOKEN,))

    def spoken(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT text FROM spoken ORDER BY id")]

    # -- message log
    def log(self, direction: str, chat: str, sender: str, text: str, note: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO messages(ts,dir,chat,sender,text,note) VALUES(?,?,?,?,?,?)",
            (time.time(), direction, chat, sender, text, note))
        self.db.execute("DELETE FROM messages WHERE id<=?", (cur.lastrowid - KEEP_MESSAGES,))
        return cur.lastrowid

    def annotate(self, row_id: int, note: str):
        self.db.execute("UPDATE messages SET note=? WHERE id=?", (note, row_id))

    def messages(self, limit: int = 100) -> list[dict]:
        rows = self.db.execute(
            "SELECT id,ts,dir,chat,sender,text,note FROM messages ORDER BY id DESC LIMIT ?", (limit,))
        keys = ("id", "ts", "dir", "chat", "sender", "text", "note")
        return [dict(zip(keys, r)) for r in rows][::-1]
