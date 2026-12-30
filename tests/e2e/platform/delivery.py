"""Cross the eight-target dispatch boundary and observe immutable native requests."""
import json
import time

import lab as l
from rfc_kind import EXEC, NS, get, k, patch, status, wait


def exercise(native, downstream, replace_leader):
    # Reuse the lifecycle profile's module and payload. Only fan-out varies.
    source = "compose-source"
    targets = ["compose-db-" + suffix for suffix in "abcdefghi"]
    l.new(source, value="one:alpha:1", outputs=["db", "db_list", "compute"])
    l.done(source)
    # Limit parallel provider bootstrap on a single node. Publish only after
    # all nine subscriptions and their initial native executions are live.
    for i in range(0, len(targets), 2):
        batch = targets[i:i + 2]
        for n in batch:
            l.new(n, dependsOn=[dict(name=source, checkOnOutputChange=True, checkOutputKeys=["db", "db_list"])])
        for n in batch:
            l.done(n)
    uids = {get("iacstack", name)["metadata"]["uid"] for name in targets}
    before = downstream(targets)
    patch(source, inputs=dict(message="two:alpha:3"))

    def requests():
        return [x for x in get("iacstackcheckrequests")["items"]
                if x["spec"].get("upstream", {}).get("name") == source]

    deadline = time.monotonic() + 200
    while not (initial := requests()):
        assert time.monotonic() < deadline
        time.sleep(0.2)
    assert 0 < len(initial) < len(targets)
    replace_leader()
    final = l.done(source, 1)
    def complete():
        event = status(source)["outputContractV2"]
        return event["workflowUID"] == final["workflowUID"] and not event.get("dispatchPending") and event

    event = wait(complete)
    batch = requests()
    observed = {x["spec"]["stackRef"]["uid"] for x in batch}
    print("cursor", event.get("dispatchReason", "finished"), len(initial), len(batch),
          "missing", sorted(uids - observed), event["eventDigest"])
    assert len(batch) == 9 and observed == uids
    events = wait(lambda: len(batch := requests()) >= 9 and all(
        x.get("status", {}).get("phase") in ("Succeeded", "Rejected", "Blocked", "Failed") for x in batch) and batch)
    assert len(events) == len(uids) == len({x["status"]["workflowUID"] for x in events}) == 9
    assert uids == {x["spec"]["stackRef"]["uid"] for x in events}
    assert {x["metadata"]["uid"] for x in initial} <= {x["metadata"]["uid"] for x in events}
    for x in events:
        up, st = x["spec"]["upstream"], x["status"]
        assert up["version"] == "v2" and up["workflowUID"] == final["workflowUID"]
        assert up["sha256"] == event["eventDigest"]
        assert x["metadata"]["uid"] == st["deliveryUID"] and st["reason"] == "ChangesDetected"
        assert get(native, st["workflow"], EXEC)["metadata"]["uid"] == st["workflowUID"]
        print("delivery", x["metadata"]["uid"], st["workflowUID"], x["spec"]["stackRef"]["uid"])
    name = events[0]["metadata"]["name"]
    denied = k("-n", NS, "patch", "iacstackcheckrequest", name, "--type=merge", "-p",
               json.dumps(dict(spec=dict(alias="different"))), fail=False)
    assert denied.returncode and get("iacstackcheckrequest", name)["spec"] == events[0]["spec"]
    assert downstream(targets) == before and len(requests()) == 9
    print("PASS fanout leader-replacement no-duplicate-check", len(initial), final["workflowUID"])
