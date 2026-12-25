"""Reference workflow steps. All authority and I/O ports belong to the installer."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import sqlite3


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def fingerprint(data):
    return sha256(encode(data)).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@dataclass(frozen=True)
class Registration:
    recipe: str
    target: str
    binding: str
    version: str
    action: str
    expected: str
    profile: str
    engine: str
    repository: str = "local"

    def validate(self):
        require(self.profile in ("direct", "manual", "conditional"), "Profile")
        require(self.engine in ("argo", "tekton"), "Engine")
        require(self.recipe in ("terraform", "opentofu", "ansible", "shell",
                                "aws-cli", "azure-cli", "custom"), "Recipe")
        require(all(isinstance(v, str) and 0 < len(v) <= 256 for v in asdict(self).values()), "Binding")


def identity(reg, request, native_uid):
    """The adapter passes a decoded controller request and verified native UID."""
    reg.validate()
    intent = request["intent"]
    require(native_uid and intent["uid"] and intent["generation"] > 0 and not intent["deleting"],
            "Inactive")
    operation = "destroy" if reg.recipe in ("terraform","opentofu") and reg.action == "retire-lab" else "apply"
    require(intent["operation"] == operation and
            intent["sourceRef"] == dict(repository=reg.repository, path=reg.recipe, version=reg.version)
            and request.get("binding", reg.binding) == reg.binding
            and request.get("pinnedReference", reg.version) == reg.version, "WrongSource")
    require(encode(intent["inputs"]) == encode(dict(target=reg.target, action=reg.action)), "Input")
    require(request["intentHash"] == fingerprint(intent), "IntentChanged")
    attempt = dict(workflow=request["workflow"], intentHash=request["intentHash"], uid=native_uid,
                   stackUID=intent["uid"], generation=intent["generation"])
    return attempt


def inspect(reg, request, native_uid, port):
    attempt = identity(reg, request, native_uid)
    # Only a fingerprint of the restricted plan is reviewable here.
    observed = port.read(reg)
    require(observed is not None, "Unreachable")
    change = observed != reg.expected
    proposal = dict(attempt=attempt, registration=asdict(reg), before=fingerprint(observed),
                    changed=change, artifact=port.prepare(reg) if change else "")
    return dict(proposal, planID=fingerprint(proposal))


class Journal:
    """Shared durable storage for a single lab. The target must enforce its own fence."""
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        self.db.execute("""CREATE TABLE IF NOT EXISTS attempts(
        id TEXT PRIMARY KEY, plan TEXT UNIQUE, target TEXT, phase TEXT, receipt TEXT)""")
        self.db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS open_writer ON attempts(target)
                        WHERE phase='Claimed'""")

    def execute(self, reg, request, uid, proposal, authority, port):
        reg.validate()
        plan = proposal["planID"]
        require(fingerprint({k: v for k, v in proposal.items() if k != "planID"}) == plan, "PlanChanged")
        attempt = proposal["attempt"]
        require(proposal["registration"] == asdict(reg) and
                attempt == identity(reg, request, uid), "AttemptChanged")
        key = fingerprint(attempt)
        target = fingerprint([reg.binding, reg.target])
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT plan,phase,receipt FROM attempts WHERE id=?", (key,)).fetchone()
            if old:
                require(old[0] == plan, "AttemptConflict")
                if old[1] == "Claimed":
                    return {"state": "Unknown", "reason": "InspectTarget"}
                return json.loads(old[2])
            require(authority.current(attempt, reg), "Stale")
            require(fingerprint(port.read(reg)) == proposal["before"], "TargetChanged")
            if not proposal["changed"]:
                require(port.read(reg) == reg.expected, "Postcondition")
                result = self.result(attempt, "NoChanges", reg)
                db.execute("INSERT INTO attempts VALUES (?,?,?,?,?)",
                           (key, plan, target, "Closed", encode(result)))
                return result
            require(port.matches(reg, proposal["artifact"]), "ArtifactMismatch")
            verdict = authority.policy(plan)
            require(verdict in ("Allow", "RequireApproval"), "Denied")
            if reg.profile == "manual" or verdict == "RequireApproval":
                require(authority.reviewed(attempt, plan), "ReviewRequired")
            require(authority.current(attempt, reg), "Stale")
            # Persist the fence before the external claim. A crash blocks re-entry.
            db.execute("INSERT INTO attempts VALUES (?,?,?,?,NULL)", (key, plan, target, "Claimed"))
        fence = authority.claim(attempt, plan, reg)
        require(fence, "NoClaim")
        require(port.matches(reg, proposal["artifact"]), "ArtifactMismatch")
        require(fingerprint(port.read(reg)) == proposal["before"], "TargetChanged")
        port.apply(reg, proposal["artifact"], fence)
        require(port.read(reg) == reg.expected, "Postcondition")
        return self.close(key, plan, attempt, reg)

    def result(self, attempt, outcome, reg):
        return {"workflow": attempt["workflow"], "intentHash": attempt["intentHash"],
                "outcome": outcome, "outputs": {"version": "v1", "workflowUID": attempt["uid"],
                "sha256": fingerprint([reg.recipe, reg.expected])}}

    def close(self, key, plan, attempt, reg):
        result = self.result(attempt, "Verified", reg)
        with self.db as db:
            row = db.execute("UPDATE attempts SET phase='Closed',receipt=? "
                             "WHERE id=? AND plan=? AND phase='Claimed'", (encode(result), key, plan))
            require(row.rowcount == 1, "ReceiptConflict")
        return result

    def recover(self, reg, proposal, authority, port):
        """Read-only reconciliation of the exact claimed operation. Never runs apply."""
        attempt, plan = proposal["attempt"], proposal["planID"]
        require(proposal["registration"] == asdict(reg) and
                fingerprint({k: v for k, v in proposal.items() if k != "planID"}) == plan, "PlanChanged")
        require(authority.closed(attempt, plan, reg) and port.read(reg) == reg.expected, "Unknown")
        return self.close(fingerprint(attempt), plan, attempt, reg)
