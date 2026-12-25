"""Local sink for allowed transitions. The source provides ordered versions."""
from hashlib import sha256
import json
import sqlite3


def record(source, resource, transition):
    if transition not in {"Requested", "Reviewed", "Granted", "Claimed", "Started",
                          "Verified", "Blocked", "Unknown", "HistoryGap"}:
        raise ValueError("UnknownTransition")
    meta = resource["metadata"]
    uid, version = meta["uid"], meta["resourceVersion"]
    if not source or not uid or not version:
        raise ValueError("IncompleteIdentity")
    key = sha256(json.dumps([source, uid, transition, version]).encode()).hexdigest()
    # Only stable pseudonymous correlation keys leave the source.
    status = resource.get("status", {})
    run = status.get("execution", {})
    refs = {"resource": uid, "workflow": run.get("workflowUID"),
            "request": run.get("runRequest", {}).get("uid"),
            "decision": run.get("acceptedApproval", {}).get("recordUID"),
            "claim": status.get("claim", {}).get("uid")}
    return dict(schema="evidence/v1", id=key, transition=transition, actor="Unknown",
                refs={k: sha256(v.encode()).hexdigest() for k, v in refs.items() if v})


class LocalSink:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, at INTEGER, body TEXT)")

    def put(self, item, now):
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?)",
                       (item["id"], now, json.dumps(item, sort_keys=True)))
        return item["id"]

    def expire(self, cutoff):
        with self.db as db:
            return db.execute("DELETE FROM events WHERE at<?", (cutoff,)).rowcount


def export(source, obj, transition, sink, checkpoint, now):
    item = record(source, obj, transition)
    for _ in range(3):
        try:
            if sink.put(item, now) == item["id"]:
                checkpoint(source, obj["metadata"]["resourceVersion"])
                return True
        except TimeoutError:
            continue
    return False
