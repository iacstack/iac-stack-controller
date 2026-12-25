"""Local sink for allowed transitions. The source provides ordered versions."""
from hashlib import sha256
import json
import sqlite3


def record(source, resource, transition, links=None):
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
            "claim": status.get("claim", {}).get("uid"),
            "gate": run.get("approval", {}).get("planID"),
            "grant": run.get("grant", {}).get("id")}
    if status.get("outputEvidence",{}).get("workflowUID") == refs["workflow"] and refs["workflow"]:
        refs["proof"] = status["outputEvidence"].get("sha256")
    if status.get("claim",{}).get("workflowUID") != refs["workflow"] or not refs["workflow"]:
        refs.pop("claim", None)
    # External correlations come from the installation's trusted audit adapter.
    # Never accept a principal or review from arbitrary object annotations.
    for k,v in (links or {}).items():
        if k not in {"pullRequest","businessDecision","actorRef","postcondition"}:
            raise ValueError("UnknownLink")
        refs[k] = v
    if any(v is not None and (not isinstance(v,str) or not 0<len(v)<=256) for v in refs.values()):
        raise ValueError("InvalidLink")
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

    def history(self, uid):
        resource = sha256(uid.encode()).hexdigest()
        for at,body in self.db.execute("SELECT at,body FROM events ORDER BY rowid"):
            event = json.loads(body)
            if event["refs"].get("resource") == resource:
                yield at,event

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
