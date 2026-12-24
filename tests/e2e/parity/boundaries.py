"""Real clock, real local backend. Run after the benchmark in its isolated Kind."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
import time
from pathlib import Path
import tempfile
from zoneinfo import ZoneInfo

import benchmark as b
import lab
from lab import (
    LAB,
    NS,
    TARGET,
    apply,
    cli,
    control,
    data,
    done,
    drift,
    get,
    grant,
    install,
    k,
    new,
    ns,
    obj,
    patch,
    run,
    status,
    wait,
)


def moment(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def when(x):
    return datetime.fromisoformat(x.replace("Z", "+00:00"))


def cron(t):
    return t.strftime("%M %H * * *")


def at_edge(edge):
    delay = edge.timestamp() - time.time()
    assert 0 < delay < 210, delay
    time.sleep(delay + 1)


def submit_retry(n, x):
    # Exercise the real admission path with an independently authorized client.
    sa = "retry-" + n
    identity = "system:serviceaccount:" + NS + ":" + sa
    apply(obj("ServiceAccount", sa, NS, "v1"))
    grant(
        NS,
        sa,
        sa,
        [dict(apiGroups=["iacstack.io"], resources=["iacstacks"], resourceNames=[n], verbs=["get"])],
        NS,
    )

    def possible(verb, resource, *args):
        return k(
            "auth", "can-i", verb, resource, "-n", NS, "--as=" + identity, *args, fail=False
        ).stdout.strip()

    assert possible("create", "iacstackretryrequests") == "no"
    assert possible("patch", "iacstacks", "--subresource=status") == "no"
    assert possible("create", "iacstackclaims") == "no"
    # Retry submission uses kubectl as transport. Pin only this temporary context.
    temp = tempfile.TemporaryDirectory(prefix=LAB + "-")
    kc = Path(temp.name) / "delegated.yaml"
    src = json.loads(k("config", "view", "--minify", "-o", "json").stdout)
    assert src["current-context"] == "kind-" + LAB
    import subprocess
    import yaml

    # Use the test client's short lived token, never a copied admin key.
    src["clusters"][0]["cluster"]["certificate-authority-data"] = k(
        "config",
        "view",
        "--minify",
        "--raw",
        "-o",
        "jsonpath={.clusters[0].cluster.certificate-authority-data}",
    ).stdout

    def transport():
        return subprocess.run(
            ["kubectl", "iacstack", "retry", n, "-n", NS, "--execution-uid", x["workflowUID"], "-o", "json"],
            env=os.environ | {"KUBECONFIG": str(kc)},
            capture_output=True,
            text=True,
            timeout=45,
        )

    try:
        src["users"] = [
            {
                "name": src["contexts"][0]["context"]["user"],
                "user": {"token": ns("create", "token", sa, "--duration=10m")},
            }
        ]
        with kc.open("x") as f:
            os.chmod(kc, 0o600)
            yaml.safe_dump(src, f)
        denied = transport()
        assert denied.returncode and any(
            s in denied.stderr.lower() for s in ("forbidden", "could not confirm retry")
        ), denied.stderr[-180:]
        assert not ns(
            "get", "iacstackretryrequest", "retry-" + x["workflow"], "--ignore-not-found", "-o", "name"
        )
        grant(
            NS,
            sa + "-create",
            sa,
            [dict(apiGroups=["iacstack.io"], resources=["iacstackretryrequests"], verbs=["create", "get"])],
            NS,
        )
        wait(lambda: possible("create", "iacstackretryrequests") == "yes", 30)
        cli("retry", n, "--execution-uid", "old", reject=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: transport(), range(2)))
        receipts = [json.loads(r.stdout) for r in results if not r.returncode]
        assert receipts and len({r["name"] for r in receipts}) == 1, [r.stderr[-150:] for r in results]
        for result in results:
            if result.returncode:
                assert any(s in result.stderr for s in ("retry unavailable", "execution UID changed")), (
                    result.stderr[-160:]
                )
        q = get("iacstackretryrequest", receipts[0]["name"])
        assert q["metadata"]["name"] == "retry-" + x["workflow"]
        assert k(
            "-n",
            NS,
            "patch",
            "iacstackretryrequest",
            q["metadata"]["name"],
            "--type=merge",
            "-p",
            '{"spec":{"attempt":900}}',
            fail=False,
        ).returncode
        assert get("iacstackretryrequest", q["metadata"]["name"])["spec"] == q["spec"]
        return {
            "uid": q["metadata"]["uid"],
            "name": q["metadata"]["name"],
            "acceptedCLI": len(receipts),
            "blockedCLI": 2 - len(receipts),
            "forbiddenBeforeGrant": True,
        }
    finally:
        temp.cleanup()


def boundaries(args):
    zone = ZoneInfo("America/Sao_Paulo")
    lab.ENGINE = args.binary
    names = [args.prefix + "-" + key for key in ("before", "after", "retry", "suspend")]
    before, after, retry, suspended = names
    cfg = lab.helm_values()
    original = json.loads(json.dumps(cfg))
    # One daily observation, with a real deny starting 60s later. A minute
    # gives the runner time to reach both sides of the same claim cutoff.
    fire = datetime.now(zone).replace(second=0, microsecond=0) + timedelta(minutes=3)
    edge = fire + timedelta(minutes=1)
    reopening = edge + timedelta(minutes=7)
    cfg["driftRemediationWindows"] = [
        dict(
            name="base",
            kind="allow",
            cron=cron(fire - timedelta(minutes=5)),
            duration="20m",
            timeZone=zone.key,
        ),
        dict(
            name="tenant",
            kind="allow",
            namespaces=[NS],
            cron=cron(fire - timedelta(minutes=4)),
            duration="20m",
            timeZone=zone.key,
        ),
        dict(name="freeze", kind="deny", namespaces=[NS], cron=cron(edge), duration="7m", timeZone=zone.key),
    ]
    report = dict(
        candidate=os.environ["CANDIDATE"],
        driver=b.DRIVER,
        binary=args.binary,
        fire=moment(fire),
        close=moment(edge),
        reopen=moment(reopening),
    )

    def record(phase, **kw):
        report[phase] = {"at": b.utc(), **kw}
        b.save(args.prefix, report)
        print(phase, report[phase], flush=True)

    install(cfg)
    try:
        recon = dict(driftCheckSchedule=dict(cron=cron(fire), timeZone=zone.key))
        for n in names:
            new(n, reconciliation=recon)
        initial = {n: done(n) for n in names}
        patch(suspended, suspend=True)
        wait(
            lambda: any(
                c["status"] == "True" and c["reason"] == "Suspended" for c in status(suspended)["conditions"]
            ),
            40,
        )
        for n in names:
            drift(n)
        for n in (before, retry):
            control(n, "preclaim")
        control(after, "claimed")
        record("prepared", uids={n: x["workflowUID"] for n, x in initial.items()})
        at_edge(fire)

        def issued(n):
            x = run(n)
            if x.get("trigger") == "DriftCheck" and x.get("grant"):
                assert x["triggerSchedule"] == "Cron" and when(x["grant"]["expiresAt"]) <= edge
                return x

        issued_retry = wait(lambda: issued(retry), 52)
        # Invalidate just the fixture target version after the plan and before claim.
        k("-n", TARGET, "annotate", "configmap", retry, "qualification=changed")
        control(retry, "run")
        issued_before = wait(lambda: issued(before), 35)
        accepted = wait(
            lambda: status(after).get("claim") if run(after).get("trigger") == "DriftCheck" else None, 45
        )
        assert (
            accepted["workflowUID"] != initial[after]["workflowUID"] and when(accepted["acceptedAt"]) < edge
        )
        assert not status(before).get("claim") and not status(retry).get("claim")
        assert all(data(n) == "external" for n in names)
        record(
            "cutoff",
            accepted=accepted["workflowUID"],
            acceptedAt=accepted["acceptedAt"],
            expiringGrant=issued_before["grant"]["expiresAt"],
            retried=issued_retry["workflowUID"],
        )
        at_edge(edge)
        control(after, "run")
        control(before, "run")
        y = done(after, 1)
        assert y["workflowUID"] == accepted["workflowUID"] and data(after) == "baseline"
        assert when(y["finishedAt"]) >= edge

        def waiting(n):
            x = run(n)
            if x.get("nextAllowedWindow") and x.get("closure") == "Confirmed":
                assert not status(n).get("claim") and not x.get("grant") and data(n) == "external"
                assert x["nextAllowedWindow"] == moment(reopening)
                return x

        deferred = wait(lambda: waiting(before), 100)
        assert deferred["workflowUID"] == issued_before["workflowUID"]
        assert run(suspended)["sequence"] == 1 and data(suspended) == "external"
        failed = wait(lambda: (x := run(retry)).get("retryEligible") and x, 80)
        assert failed["closure"] == "Confirmed" and failed["reason"] == "ExecutionFailed"
        assert "TARGET_CHANGED" in cli("logs", retry, "--step", "apply")
        receipt = submit_retry(retry, failed)
        repeated = wait(lambda: waiting(retry), 130)
        assert repeated["trigger"] == "ManualRetry" and repeated["origin"] == "DriftCheck"
        assert (
            repeated["attempt"] == 1
            and repeated["sequence"] == 3
            and repeated["retryRequest"]["uid"] == receipt["uid"]
        )
        assert repeated["workflowUID"] != failed["workflowUID"]
        cli("retry", retry, "--execution-uid", failed["workflowUID"], reject=True)
        record(
            "closed",
            resumed=y["workflowUID"],
            lateClaim=deferred["reason"],
            retry=receipt,
            nextAllowedWindow=repeated["nextAllowedWindow"],
            retryUID=repeated["workflowUID"],
        )
        assert time.time() < reopening.timestamp()
        # The closed calendar cannot block explicit reconciliation or desired changes.
        lab.slot(before, 1)
        lab.change(after, "new-desired")
        patch(suspended, suspend=False, inputs={"message": "resumed"})
        new(args.prefix + "-new")
        for n, seq, value in (
            (before, 2, "baseline"),
            (after, 2, "new-desired"),
            (suspended, 1, "resumed"),
            (args.prefix + "-new", 0, "baseline"),
        ):
            finished = done(n, seq)
            assert data(n) == value and not finished.get("nextAllowedWindow")
            assert finished["trigger"] == ("OnDemand" if n == before else "GitOps")
            assert status(n)["claim"]["workflowUID"] == finished["workflowUID"]
        assert time.time() < reopening.timestamp()
        assert waiting(retry)
        patch(retry, suspend=True)
        record("explicit", created=True, resumed=True, request=True, changed=True)
    finally:
        for n in (after, before, retry):
            control(n, "run")
        install(original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", choices=["tofu", "terraform"], required=True)
    parser.add_argument("--execution-engine", choices=["argo", "tekton"], required=True)
    parser.add_argument("--prefix", default="compose-edge")
    args = parser.parse_args()
    assert (
        __debug__
        and LAB.startswith("iacstack-rfc005-007-")
        and k("config", "current-context").stdout.strip() == "kind-" + LAB
    )
    assert args.prefix.startswith("compose-edge")
    b.DRIVER = args.execution_engine
    boundaries(args)
