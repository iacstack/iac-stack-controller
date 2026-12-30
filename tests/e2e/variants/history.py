"""Correlate closed attempts before and after restart, using CLI and direct GET."""
from hashlib import sha256
import json
import os

import lab as l
import live as v
from rfc_kind import EXEC, NS, cli, get, install, k, patch, pending, run, status, wait


def stable(n, attempts, check_uid=None):
    expected = {x["workflowUID"] for x in attempts}
    assert len(expected) == len(attempts)

    def read():
        s = status(n)
        assert "executionHistory" not in s
        x = s["execution"]
        assert x["workflowUID"] == attempts[-1]["workflowUID"] and x["sequence"] == attempts[-1]["sequence"]
        assert x["closure"] != "Unknown" or "finishedAt" not in x
        if check_uid:
            assert s["check"]["workflowUID"] == check_uid
        fields = {k: x.get(k) for k in ("workflowUID", "sequence", "closure", "result", "acceptedApproval")}
        return sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()

    first = read()
    v.replace_leader()
    assert first == read()
    print("PASS restart current execution", n, v.uid(n), first, len(expected))


def retry_review():
    n = "compose-reviewlog"
    l.new(n, "review-", reconciliation=dict(retryPolicy=dict(strategy="Fixed", interval="5s", maxRetries=1)))
    first = pending(n)
    k("-n", EXEC, "delete", v.b.native(), first["workflow"], "--cascade=foreground", "--timeout=110s")
    retry = pending(n, first["workflowUID"])
    assert retry["trigger"] == "Retry" and not l.data(n)
    cli("approve", n, "--plan-id", retry["approval"]["planID"])
    approved = l.done(n, first["sequence"])
    assert approved["workflowUID"] == retry["workflowUID"]
    patch(n, inputs=dict(message="declined"))
    other = pending(n, retry["workflowUID"])
    cli("approve", n, "--plan-id", retry["approval"]["planID"], reject=True)
    cli("reject", n, "--plan-id", other["approval"]["planID"])
    rejected = l.done(n, approved["sequence"], None)
    assert rejected["workflowUID"] == other["workflowUID"] and l.data(n) == "baseline"
    assert rejected["result"] == "ReconcileBlocked" and rejected["acceptedApproval"]["decision"] == "Reject"
    stable(n, [first, approved, rejected])


def edits():
    n = "compose-logedit"
    l.new(n)
    first = l.done(n)
    patch(n, inputs=dict(message="second"))
    second = l.done(n, 1)
    snap = v.downstream([n])
    q = json.loads(cli("check", n, "--name", "log-read", "-o", "json"))["receipt"]
    check = wait(lambda: (s := get("iacstackcheckrequest", q["name"]).get("status", {}))
                 .get("phase") == "Succeeded" and s)
    assert check["reason"] == "NoChanges" and v.downstream([n]) == snap
    l.control(n, "claimed")
    try:
        patch(n, inputs=dict(message="cancelled"))
        uid = wait(lambda: (u := status(n).get("claim", {}).get("workflowUID")) and u != second["workflowUID"] and u)
        spec = dict(shutdown="Terminate") if v.ARGO else dict(status="Cancelled")
        k("-n", EXEC, "patch", v.b.native(), run(n)["workflow"], "--type=merge", "-p", json.dumps(dict(spec=spec)))
        interrupted = l.done(n, 2, None)
        assert interrupted["workflowUID"] == uid and interrupted["closure"] == "Unknown"
        assert not interrupted.get("finishedAt") and not interrupted["retryEligible"]
        cli("retry", n, "--execution-uid", uid, reject=True)
    finally:
        l.control(n, "run")
    stable(n, [first, second, interrupted], check["workflowUID"])
    assert l.data(n) == "second" and run(n)["sequence"] == 3


def drift():
    n = "compose-logdrift"
    l.new(n, reconciliation=dict(driftCheckInterval="75s"))
    first = l.done(n)
    l.drift(n)
    corrected = l.done(n, 1)
    assert corrected["trigger"] == "DriftCheck" and l.data(n) == "baseline"
    stable(n, [first, corrected])


def exercise(cfg):
    v.features(cfg)
    cfg["configRevision"] = "log-" + os.environ["CANDIDATE"][:12]
    install(cfg)
    checks = [v.test_case(edits)]
    with v.b.review_access():
        checks.append(v.test_case(retry_review))
    checks.append(v.test_case(drift))
    assert all(checks)
