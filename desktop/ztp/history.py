"""Recent completed transfers on this device."""
from contextlib import closing
import sqlite3


class History:
    def __init__(self, database):
        self.database = database

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=3)
        db.execute("""CREATE TABLE IF NOT EXISTS transfers (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, direction TEXT NOT NULL,
            finished TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        return db

    def record(self, name, direction):
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO transfers(name, direction) VALUES (?, ?)", (name, direction))
            db.execute("DELETE FROM transfers WHERE id NOT IN "
                       "(SELECT id FROM transfers ORDER BY id DESC LIMIT 100)")

    def recent(self):
        with closing(self._connect()) as db:
            return db.execute("SELECT datetime(finished, 'localtime'), direction, name "
                              "FROM transfers ORDER BY id DESC").fetchall()
