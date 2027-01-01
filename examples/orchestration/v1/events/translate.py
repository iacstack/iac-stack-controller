"""Transport supplies authenticated identity. This adapter has no network client."""
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalize(event):
    if event.get("version") == "0":
        detail = event["detail"]
        return dict(version=detail["version"], source=event["source"],
                    eventId=event["id"], occurredAt=event["time"],
                    targetKey=detail["targetKey"], eventType=event["detail-type"])
    return {k: event[k] for k in ("source", "version", "eventId", "occurredAt", "targetKey", "eventType")}


def request(stack, route, name):
    meta, status = stack["metadata"], stack["status"]
    caps = status["capabilities"]
    if (stack["apiVersion"] not in ("iacstack.io/v1beta1", "iacstack.io/v1alpha1") or stack["kind"] != "IaCStack"
            or (meta["namespace"], meta["name"], meta["uid"]) != (route["namespace"], route["name"], route["uid"])
            or meta.get("deletionTimestamp") or stack["spec"].get("suspend")
            or stack["spec"].get("reconciliation", {}).get("mode") == "OnDemand"
            or stack["spec"].get("lifecycle", {}).get("destroy")
            or (route.get("environment") and route["environment"] !=
                meta.get("labels", {}).get("iacstack.io/environment"))
            or caps["version"] != "v1" or caps["check"] is not True
            or caps["integrationHash"] != route["integrationHash"]
            or caps["generation"] != meta["generation"] or status["observedGeneration"] != meta["generation"]
            or not caps["alias"] or not all(re.fullmatch("[0-9a-f]{64}", caps[k])
                                            for k in ("intentHash", "integrationHash", "resolutionHash"))):
        raise ValueError("UnavailableTarget")
    ref = {k: meta[k] for k in ("name", "uid", "generation")}
    ref["revisionAnnotation"] = meta.get("annotations", {}).get("iacstack.io/revision", "")
    spec = {k: caps[k] for k in ("alias", "intentHash", "integrationHash", "resolutionHash")}
    spec.update(operation="Check", stackRef=ref)
    return dict(apiVersion="iacstack.io/v1beta1", kind="IaCStackCheckRequest",
                metadata=dict(name=name, namespace=meta["namespace"]), spec=spec)


class Translator:
    def __init__(self, path, routes, api, limit=100):
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        self.routes, self.api, self.limit = routes, api, limit
        self.db.execute("""CREATE TABLE IF NOT EXISTS reservations(
          id TEXT PRIMARY KEY, payload TEXT, target TEXT, occurred REAL,
          body TEXT, receipt TEXT, state TEXT)""")

    def deliver(self, principal, raw, now):
        e = normalize(raw)
        route = self.routes[principal, e["source"], e["targetKey"]]
        if e["eventType"] != "configuration.changed" or e["version"] != "v1":
            raise ValueError("UnsupportedEvent")
        if not re.fullmatch("[a-zA-Z0-9._-]{1,128}", e["eventId"]):
            raise ValueError("InvalidID")
        ts = datetime.fromisoformat(e["occurredAt"])
        if ts.tzinfo is None or not 0 <= (now - ts).total_seconds() <= 300:
            raise ValueError("Stale")
        e["occurredAt"] = ts.astimezone(timezone.utc).isoformat()
        target = route["destination"]
        key = digest([e["source"], e["eventId"], target, "Check"])
        name = "event-" + key[:48]
        self.api.authorize(route, "Check")
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT payload,body,receipt FROM reservations WHERE id=?", (key,)).fetchone()
            if existing:
                if existing[0] != digest(e):
                    raise ValueError("Conflict")
                if json.loads(existing[1])["spec"]["stackRef"]["uid"] != route["uid"]:
                    raise ValueError("UnavailableTarget")
                if existing[2]:
                    return existing[2]
                body = json.loads(existing[1])
            else:
                count, latest = db.execute("""SELECT count(*),max(occurred) FROM reservations
                  WHERE target=? AND occurred>?""", (target, now.timestamp()-300)).fetchone()
                if count >= self.limit:
                    raise ValueError("RateLimited")
                if latest and ts.timestamp() < latest:
                    raise ValueError("OutOfOrder")
                body = request(self.api.stack(route), route, name)
                db.execute("INSERT INTO reservations VALUES (?,?,?,?,?,NULL,'Reserved')",
                           (key, digest(e), target, ts.timestamp(), json.dumps(body)))
        # Commit before CREATE. A process restart can only read this name.
        try:
            result = None if existing else self.api.create_check(body)
        except (TimeoutError, FileExistsError):
            result = None
        if not result:
            try:
                result = self.api.get_check(route, name)
            except FileNotFoundError:
                result = None
        if not result:
            return "UnknownDelivery"
        m = result["metadata"]
        if (not m.get("uid") or m.get("deletionTimestamp")
                or any(m.get(k) != v for k, v in body["metadata"].items())
                or any(result[k] != body[k] for k in ("apiVersion", "kind", "spec"))):
            raise ValueError("ReceiptMismatch")
        with self.db as db:
            updated = db.execute("""UPDATE reservations SET receipt=?,state='Observed'
               WHERE id=? AND (receipt IS NULL OR receipt=?)""", (m["uid"], key, m["uid"]))
            if updated.rowcount != 1:
                raise ValueError("ReceiptConflict")
        return m["uid"]
