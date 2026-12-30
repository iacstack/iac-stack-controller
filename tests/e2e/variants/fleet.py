"""Measure the same creation and update wave on two fresh, isolated profiles."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import time

import benchmark as b
import lab as l
import live as v
from rfc_kind import NS, EXEC, get, patch, wait


def stacks():
    return {s["metadata"]["name"]: s for s in get("iacstacks")["items"]}


def footprint(stage):
    counts = {}
    for resource in [b.native(), "pods", "pvc"] + ([] if v.ARGO else ["taskruns"]):
        counts[resource] = len(get(resource, namespace=EXEC)["items"])
    counts["checks"] = len(get("iacstackcheckrequests")["items"])
    counts["stacks"] = len(stacks())
    print("objects", stage, json.dumps(counts, sort_keys=True))
    assert counts["checks"] == 0


def sample(stage):
    b.sample(stage)
    row = json.loads((b.OUT / "samples.jsonl").read_text().splitlines()[-1])
    print("metrics", json.dumps(row, sort_keys=True))


def wave(names, seq, enabled):
    start = tick = time.monotonic()
    sent, latency = {}, {}
    observations = defaultdict(set)
    switched = False

    def send(name):
        sent_at = time.monotonic()
        if seq == 1:
            l.new(name, value=name, outputs=["db", "db_list"])
        else:
            patch(name, inputs=dict(message=name + "-next"))
        return name, sent_at

    with ThreadPoolExecutor(max_workers=2) as pool:
        while len(latency) < len(names):
            assert time.monotonic() - start < 2400
            slots = 5 - (len(sent) - len(latency))
            sent.update(pool.map(send, names[len(sent):len(sent) + slots]))
            if seq == 2 and not switched and len(latency) >= 25:
                v.replace_leader()
                switched = True
            current = stacks()
            for name in sent.keys() - latency.keys():
                s = current[name].get("status", {})
                x = s.get("execution", {})
                assert x.get("sequence", 0) <= seq
                if x.get("sequence") != seq:
                    continue
                if uid := x.get("workflowUID"):
                    observations[name].add(uid)
                if x.get("closure") in ("Confirmed", "Unknown"):
                    print("closed", seq, name, x.get("reason"), x.get("workflowUID"))
                    assert x["closure"] == "Confirmed" and x["reason"] == "Verified" and x["finishedAt"]
                    assert s["claim"]["workflowUID"] == x["workflowUID"] and len(observations[name]) == 1
                    latency[name] = time.monotonic() - sent[name]
            if time.monotonic() >= tick:
                sample(str(seq))
                tick = time.monotonic() + 30
            if not slots:
                time.sleep(2)
    elapsed = time.monotonic() - start
    print("performance", enabled, seq, len(latency), "wall_s", round(elapsed, 2),
          "p95_s", round(sorted(latency.values())[94], 2), "per_min", round(60 * len(latency) / elapsed, 3))
    assert switched == (seq == 2)
    states = b.state_items(names)
    assert len(states) == len({r["lineage"] for r in states.values()}) == 100
    cms = {c["metadata"]["name"]: c for c in get("cm", namespace=l.TARGET)["items"]}
    all_uids = defaultdict(set)
    for flow in get(b.native(), namespace=EXEC)["items"]:
        m = flow["metadata"]
        key = (m.get("labels", {}).get("iacstack.io/stack-name") if v.ARGO
               else m["annotations"]["iacstack.io/stack"])
        all_uids[key].add(m["uid"])
    for n in names:
        assert observations[n] <= all_uids[n] and len(all_uids[n]) == seq
        assert states[n]["message"] == cms[n]["data"]["message"] == n + ("-next" if seq == 2 else "")
        assert not states[n]["target"] or states[n]["target"] == cms[n]["metadata"]["uid"]
        assert "executionHistory" not in current[n]["status"]
        for data, limit in ((current[n]["status"], 512 << 10), (current[n], 1 << 20)):
            assert len(json.dumps(data, separators=(",", ":")).encode()) <= limit
    footprint(seq)
    return states


def measure(cfg, enabled):
    if enabled:
        v.features(cfg)
    wait(lambda: get("deployment", "candidate")["status"].get("readyReplicas") == 2)
    assert not stacks()
    names = ["compose-fleet-x" + str(i) for i in range(100)]
    footprint(0)
    first = wave(names, 1, enabled)
    last = wave(names, 2, enabled)
    for n in names:
        assert all(first[n][k] == last[n][k] for k in ("lineage", "target", "uid"))
        assert last[n]["serial"] > first[n]["serial"]
    time.sleep(15)
    stable = stacks()
    for i in range(3):
        time.sleep(20)
        sample("settled")
        now = stacks()
        changes = [n for n in names if now[n]["metadata"]["resourceVersion"] != stable[n]["metadata"]["resourceVersion"]]
        print("settled changes", i, len(changes))
        assert not changes
    assert b.state_items(names) == last
    print("PASS 100 creations + 100 updates", enabled)


def exercise(cfg):
    measure(cfg, False)
