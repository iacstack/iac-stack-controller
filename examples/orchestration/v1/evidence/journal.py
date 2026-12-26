"""Crash-safe export outbox. One checkpoint stream per authorized source and watch."""
import json
import sqlite3
from evidence.export import record


class Outbox:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        self.db.execute("CREATE TABLE IF NOT EXISTS watermark(source TEXT PRIMARY KEY, version TEXT)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS pending(
         id TEXT PRIMARY KEY, source TEXT, version TEXT, payload TEXT, observed INTEGER)""")

    def resume(self, source):
        row = self.db.execute("SELECT version FROM watermark WHERE source=?", (source,)).fetchone()
        return row and row[0]

    def accept(self, source, resource, transition, now, links=None):
        item = record(source, resource, transition, links)
        version = resource["metadata"]["resourceVersion"]
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO pending VALUES (?,?,?,?,?)",
                       (item["id"], source, version, json.dumps(item, sort_keys=True), now))

    def flush(self, source, sink):
        while True:
            row = self.db.execute("SELECT id,version,payload,observed FROM pending "
                                  "WHERE source=? ORDER BY rowid LIMIT 1", (source,)).fetchone()
            if not row:
                return True
            key, version, payload, observed = row
            try:
                if sink.put(json.loads(payload), observed) != key:
                    return False
            except (ConnectionError, TimeoutError):
                return False
            with self.db as db:
                if db.execute("DELETE FROM pending WHERE id=?", (key,)).rowcount:
                    db.execute("INSERT OR REPLACE INTO watermark VALUES (?,?)", (source, version))

    def follow(self, source, stream, sink, clock):
        if not self.flush(source, sink):
            return False
        for event in stream(self.resume(source)):
            if event.get("expired"):
                # A relist after history expiry cannot recover intervening transitions.
                self.accept(source, {"metadata":{"uid":"gap", "resourceVersion":event["relistVersion"]}},
                            "HistoryGap", clock())
            else:
                self.accept(source, event["resource"], event["transition"], clock(), event.get("links"))
            if not self.flush(source, sink):
                return False
        return True
