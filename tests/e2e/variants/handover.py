"""Paired Tekton measurements. The lab overlay logs fixed tokens on stderr only."""
import os
import re
import time

import fleet
import live
from rfc_kind import EXEC, NS, get, k

ROW = re.compile(
    r"XP \d{13} (?:manager|compose-fleet-x(?:2[2-9]|3[0-4])) [a-z-]+ "
    r"[a-f0-9-]{1,36} [0-9-]+ [0-9]+ [a-f0-9-]{1,36} [a-zA-Z-]+ [0-9]+ [0-9a-f-]{1,36} -?[0-9]+"
)


def emit(ns, pod, since, *args):
    data = k("-n", ns, "logs", pod, *args, fail=False)
    rows = []
    for line in data.stdout.splitlines():
        if ROW.fullmatch(line) and int(line.split()[1]) >= since:
            print("probe", pod, line)
            rows.append(line.split())
    return rows


def lease(stage):
    obj = get("lease", "iacstack-controller.iacstack.io")
    meta, spec = obj["metadata"], obj["spec"]
    leader = spec["holderIdentity"].split("_")[0]
    print("lease", stage, time.time_ns() // 1000000, meta["uid"], meta["resourceVersion"],
          leader, spec.get("acquireTime"), spec.get("renewTime"), spec.get("leaseTransitions"))
    return leader


def exercise(cfg):
    profile = os.environ["PROFILE"]
    assert profile in ("direct-switch", "v2-switch", "direct-steady", "v2-steady")
    switch = profile.endswith("-switch")
    enabled = profile.startswith("v2-")
    print("pair", profile)
    replace = live.replace_leader
    clocks = []

    def cut():
        old = lease("before")
        start = time.time_ns() // 1000000
        clocks.append((old, start))
        if switch:
            replace()
            assert lease("after") != old
        else:
            print("control stable leader", old)

    def capture(complete=False):
        old, start = clocks[0]
        pod = lease("end")
        controller = emit(NS, pod, start - 10000)
        runner = []
        for item in get("pods", namespace=EXEC)["items"]:
            name = item["metadata"]["name"]
            if re.match(r"^compose-fleet-x(?:2[2-9]|3[0-4])-.*-2-apply-pod$", name):
                runner.extend(emit(EXEC, name, start - 10000, "-c", "step-main"))
        print("observations", len(controller), len(runner))
        assert bool(old != pod) == switch
        assert any(r[3] == "dequeue" for r in controller)
        assert any(r[3] == "runner-start" for r in runner)
        if switch:
            assert any(r[3] == "elected" for r in controller)
        if complete:
            # Only require full records for attempts that started inside the sample.
            starts = [r for r in runner if r[3] == "runner-start"]
            for start_row in starts:
                sample = [r for r in runner if r[2] == start_row[2]]
                attempt, = [r for r in sample if r[3] == "create-attempt"]
                created, = [r for r in sample if r[3] == "created"]
                verified, = [r for r in sample if r[3] == "receipt-verified"]
                assert created[4] == verified[10] != "-"
                assert attempt[4] == verified[4] != "-" and attempt[7] == verified[7] != "-"
                assert int(verified[1]) <= int(start_row[11])
            print("PASS sampled claims", len(starts))

    live.replace_leader = cut
    try:
        count = fleet.measure(cfg, enabled)
        assert count == (30 if enabled else 0)
        print("PASS bounded series", count)
    except Exception:
        if clocks:
            time.sleep(5)
            try:
                capture()
            except Exception as e:
                print("probe incomplete", type(e).__name__)
        raise
    finally:
        live.replace_leader = replace
    capture(complete=True)
    print("PASS pair", profile)
