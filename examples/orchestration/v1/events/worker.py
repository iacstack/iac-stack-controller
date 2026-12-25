"""One process per authenticated event source. The deployment supplies the transport."""
from datetime import datetime, timezone
import json

from events.translate import normalize, digest, Translator


class CheckClient:
    """Only the three namespaced actions needed by the adapter are exposed."""
    def __init__(self, transport, authorize):
        self.transport = transport
        self.permit = authorize

    def authorize(self, route, kind):
        if kind != "Check" or not all(self.permit(route, verb, resource) for verb, resource in (
            ("get", "iacstacks"), ("create", "iacstackcheckrequests"), ("get", "iacstackcheckrequests")
        )):
            raise PermissionError()

    def stack(self, route):
        return self.transport.get(route["namespace"], "iacstacks", route["name"])

    def get_check(self, route, name):
        return self.transport.get(route["namespace"], "iacstackcheckrequests", name)

    def create_check(self, body):
        if body["spec"]["operation"] != "Check" or body["kind"] != "IaCStackCheckRequest":
            raise PermissionError()
        return self.transport.create(body["metadata"]["namespace"], "iacstackcheckrequests", body)


class Worker:
    def __init__(self, path, routes, api, environment, limit=100):
        self.bridge = Translator(path, routes, api, limit)
        self.db = self.bridge.db
        self.environment = environment
        self.db.execute("""CREATE TABLE IF NOT EXISTS inbox(
         id TEXT PRIMARY KEY, event TEXT, route TEXT, principal TEXT, next INTEGER, attempts INTEGER)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS dead(
         id TEXT PRIMARY KEY, reason TEXT, at INTEGER)""")

    def receive(self, principal, raw, now):
        # The principal comes from verified transport metadata, never from raw.
        event = normalize(raw)
        if not all(type(v) is str and 0 < len(v) <= 160 for v in event.values()):
            raise ValueError("EventShape")
        route = self.bridge.routes[principal, event["source"], event["targetKey"]]
        if route["environment"] != self.environment:
            raise PermissionError()
        if raw.get("version") == "0" and (route.get("busAccount") != raw.get("account")
                                           or not route.get("busAccount")
                                           or raw.get("region") != route.get("region")
                                           or not route.get("region")):
            raise PermissionError()
        event["occurredAt"] = datetime.fromisoformat(event["occurredAt"])
        if not event["occurredAt"].tzinfo:
            raise ValueError("Clock")
        event["occurredAt"] = event["occurredAt"].astimezone(timezone.utc).isoformat()
        key = digest([event["source"], event["eventId"], route["destination"], "Check"])
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT event FROM inbox WHERE id=?", (key,)).fetchone()
            if row and digest(json.loads(row[0])) != digest(event):
                raise ValueError("Conflict")
            if not db.execute("SELECT 1 FROM dead WHERE id=?", (key,)).fetchone():
                db.execute("INSERT OR IGNORE INTO inbox VALUES (?,?,?,?,?,0)",
                           (key, json.dumps(event), digest(route), principal, int(now.timestamp())))
        return key

    def pump(self, now, batch=16):
        results = {}
        stamp = int(now.timestamp())
        rows = self.db.execute("SELECT * FROM inbox WHERE next<=? ORDER BY rowid LIMIT ?",
                               (stamp, min(100, max(1, batch)))).fetchall()
        for key, body, frozen, principal, _, tries in rows:
            event = json.loads(body)
            result, retry = "InvalidEvent", False
            try:
                route = self.bridge.routes[principal, event["source"], event["targetKey"]]
                if route["environment"] != self.environment or digest(route) != frozen:
                    raise PermissionError()
                result = self.bridge.deliver(principal, event, now)
                retry = result == "UnknownDelivery"
                if not retry:
                    with self.db as db:
                        db.execute("DELETE FROM inbox WHERE id=?", (key,))
                    results[key] = result
                    continue
            except (TimeoutError, ConnectionError):
                result, retry = "TransportUnavailable", True
            except ValueError as exc:
                if str(exc) in {"Conflict", "RateLimited", "Stale", "OutOfOrder", "ReceiptMismatch",
                                "UnavailableTarget", "ReceiptConflict", "UnsupportedEvent"}:
                    result = str(exc)
                retry = result == "RateLimited"
            except (PermissionError, KeyError):
                result = "ScopeChanged"
            with self.db as db:
                if retry and tries < 3:
                    db.execute("UPDATE inbox SET attempts=attempts+1,next=? WHERE id=? AND attempts=?",
                               (stamp+2**tries, key, tries))
                else:
                    db.execute("INSERT OR IGNORE INTO dead VALUES (?,?,?)", (key, result, stamp))
                    db.execute("DELETE FROM inbox WHERE id=?", (key,))
            results[key] = result
        return results
