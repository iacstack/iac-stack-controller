"""Optional matched pair at end of this disposable benchmark, before cluster cleanup."""

from concurrent.futures import ThreadPoolExecutor
import json
import re
import time

from benchmark import LAB, OUT, NS, cli, items, k, save, snapshot, utc, verify, wait
from lab import TARGET


def counters():
    result = {}
    for p in items(NS, "pods"):
        meta = p["metadata"]
        if meta["labels"].get("app") != "iacstack-controller":
            continue
        raw = k("get", "--raw", f"/api/v1/namespaces/{NS}/pods/{meta['name']}:8080/proxy/metrics").stdout
        readings = {}
        for line in raw.splitlines():
            if line.startswith('controller_runtime_reconcile_total{controller="iacstack",'):
                key = re.search('result="([a-z_]+)"', line)[1]
                readings[key] = float(line.split()[-1])
            if line.startswith("process_cpu_seconds_total "):
                readings["cpu"] = float(line.split()[-1])
        result[meta["uid"]] = readings
    assert len(result) == 2
    return dict(at=utc(), values=result)


def sample(name):
    before = counters()
    snapshot(name)
    after = counters()
    assert sorted(before["values"]) == sorted(after["values"])
    save(name + "-counters", [before, after])


def main():
    if (
        not __debug__
        or not LAB.startswith("iacstack-rfc005-007-")
        or k("config", "current-context").stdout.strip() != "kind-" + LAB
    ):
        raise SystemExit("Expected benchmark Kind")
    assert (OUT / "operations.json").is_file()
    held = {
        r["name"]: r["uid"]
        for r in json.loads((OUT / "holding-rows.json").read_text())
        if r["name"] != "compose-hold-x0"
    }
    assert all(re.fullmatch(r"compose-hold-x[0-9]+", n) for n in held)

    def gates():
        stacks = {
            s["metadata"]["name"]: s["status"] for s in items(NS, "iacstack") if s["metadata"]["name"] in held
        }
        assert stacks.keys() == held.keys()
        for n, s in stacks.items():
            assert not s.get("claim") and s["execution"]["workflowUID"] == held[n]
        return {n: s["execution"] for n, s in stacks.items()}

    sample("before-rejection")

    def reject(pair):
        name, x = pair
        assert x.get("approvalState") == "Pending" and x["approval"]["pending"]
        cli("reject", name, "--plan-id", x["approval"]["planID"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(reject, gates().items()))

    def closed():
        return all(
            y.get("closure") == "Confirmed"
            and y.get("result") == "ReconcileBlocked"
            and y.get("reason") == "ExecutionBlocked"
            for y in gates().values()
        )

    wait(closed, 240)
    assert all(
        s["status"]["result"]["reason"] == "ApprovalRejected"
        for s in items(NS, "iacstack")
        if s["metadata"]["name"] in held
    )
    assert not any(c["metadata"]["name"] in held for c in items(TARGET, "cm"))
    originals = json.loads((OUT / "verified-states.json").read_text())
    assert verify(list(originals)) == originals
    time.sleep(25)
    sample("after-rejection")
    print("PASS", len(held), "rejections; original states preserved", len(originals), flush=True)


if __name__ == "__main__":
    main()
