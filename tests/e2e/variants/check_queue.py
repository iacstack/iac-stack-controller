"""Hold one real check before submission and observe the queue and lost request."""
from hashlib import sha256
import json
import time

import events
import live as v
import lab as l
from rfc_kind import NS, EXEC, apply, cli, get, k, status, wait


def exercise(cfg):
    v.features(cfg)
    name = "compose-queue"
    canary = "private-queue-canary"
    l.new(name, value=canary)
    l.done(name)
    before = v.downstream([name])
    native = v.b.native()
    prior = {x["metadata"]["uid"] for x in get(native, namespace=EXEC)["items"]}
    events.gate("after", name)
    try:
        receipt = json.loads(cli("check", name, "--name", "head", "-o", "json"))["receipt"]
        wait(lambda: status(name).get("check", {}).get("uid") == receipt["uid"])
        base = get(events.CHECKS, "head")
        assert not base.get("status", {}).get("workflowUID")
        # Keep the first reservation. Unblock status writes for the other 16 requests.
        k("patch", "validatingadmissionpolicy", events.POLICY, "--type=merge", "-p", json.dumps(dict(
          spec=dict(matchConditions=[dict(name="one-request", expression=f"request.namespace == '{NS}' && request.name == 'head'")]))))
        time.sleep(4)
        names = [f"pending-{i:02}" for i in range(1, 17)]
        for n in names:
            doc = l.obj("IaCStackCheckRequest", n, spec=base["spec"])
            k("create", "-f", "-", data=json.dumps(doc))

        def full():
            rows = {q["metadata"]["name"]: q.get("status", {}) for q in get(events.CHECKS)["items"]}
            return (len(rows) == 17 and rows[names[-1]].get("reason") == "QueueFull"
                    and all(rows[n].get("reason") == "Queued" for n in names[:-1]) and rows)

        rows = wait(full, 100)
        assert not any(q.get("workflowUID") for q in rows.values())
        assert v.downstream([name]) == before
        print("PASS 16+1", receipt["uid"], len(rows), rows[names[-1]]["phase"], rows[names[-1]]["reason"])
        k("-n", NS, "delete", events.CHECKS, *names)
        k("-n", NS, "delete", events.CHECKS, "head")
        wait(lambda: status(name).get("check", {}).get("reason") == "CheckRequestMissing")
        assert "executionHistory" not in status(name)
        lost = status(name)["check"]
        assert lost["uid"] == receipt["uid"] and lost["closure"] == "Unknown"
        assert "finishedAt" not in lost and lost["reason"] == "CheckRequestMissing"
        assert canary not in json.dumps(lost)
        print("PASS lost reservation", lost["uid"], lost["closure"], lost["reason"],
              sha256(json.dumps(lost, sort_keys=True).encode()).hexdigest())
    finally:
        events.ungate()
    v.replace_leader()
    assert status(name)["check"] == lost
    assert v.downstream([name]) == before
    k("-n", EXEC, "patch", "sa", "checker", "--type=merge", "-p", '{"automountServiceAccountToken":true}')
    try:
        cli("check", name, "--name", "no-isolation", "-o", "json")
        wait(lambda: get(events.CHECKS, "no-isolation").get("status", {}).get("reason") == "UnsafeCheckIdentity")
        assert {x["metadata"]["uid"] for x in get(native, namespace=EXEC)["items"]} == prior
        assert v.downstream([name]) == before
        print("PASS unsafe identity refused", name)
    finally:
        k("-n", EXEC, "patch", "sa", "checker", "--type=merge", "-p", '{"automountServiceAccountToken":false}')
    metrics = k("get", "--raw", f"/api/v1/namespaces/{NS}/pods/{v.leader()}:8080/proxy/metrics").stdout
    assert "iacstack_" in metrics and canary not in metrics
    pages = json.dumps(status(name)["check"])
    assert canary not in pages and "executionHistory" not in status(name)
    print("PASS canary absent", len(metrics), len(pages))
