"""Small DIRECT-016 observation on the existing typed Tekton Kind smoke, never a load gate."""
import argparse
import collections
import copy
import datetime
import json
import math
import re
import secrets
import statistics
import time

from smoke import call, get, guard, require

NS = "typed-tekton"
COUNT = 12
SECONDS = 60


def submit(items):
    call("-n", NS, "create", "-f", "-", data=json.dumps(dict(apiVersion="v1", kind="List", items=items)))


def counters():
    # Only aggregate counters. Response sizes include other API clients.
    total = collections.Counter()
    for line in call("get", "--raw", "/metrics").splitlines():
        if not line.startswith(("apiserver_request_total{", "apiserver_response_sizes_sum{")):
            continue
        if 'group="iacstack.io"' not in line or 'verb="LIST"' not in line:
            continue
        resource = re.search('resource="([a-z]+)"', line)
        if resource:
            prefix = "lists" if line.startswith("apiserver_request") else "bytes"
            total[prefix + "/" + resource[1]] += int(float(line.split()[-1]))
    require("lists/iacstackrunrequests" in total)
    return total


def sample(cluster):
    stats = json.loads(call("get", "--raw", "/api/v1/nodes/" + cluster + "-control-plane/proxy/stats/summary"))
    usage = collections.Counter()
    for pod in stats["pods"]:
        component = {"platform-system": "controller", "tekton-pipelines": "engine",
                     NS: "runner"}.get(pod["podRef"]["namespace"])
        if component and "usageNanoCores" in pod.get("cpu", {}) and "workingSetBytes" in pod.get("memory", {}):
            usage[component + "/mCPU"] += pod["cpu"]["usageNanoCores"] / 1e6
            usage[component + "/MiB"] += pod["memory"]["workingSetBytes"] / (1024 * 1024)
    return usage


def stamp(value):
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def window(cluster, name, requests):
    previous = get(NS, "iacstackrunrequests")["items"]
    require(all(r["status"].get("finishedAt") for r in previous))
    before = counters()
    start = time.monotonic()
    if requests:
        submit(requests)
    samples = []
    for offset in range(5, SECONDS, 5):
        time.sleep(max(0, start + offset - time.monotonic()))
        samples.append(sample(cluster))
    time.sleep(max(0, start + SECONDS - time.monotonic()))
    delta = counters()
    delta.subtract(before)
    elapsed = time.monotonic() - start
    result = dict(window=name, retained=len(previous), submitted=len(requests), seconds=round(elapsed, 2),
                  api=dict(delta), samples=len(samples), usage={})
    for key in sorted(set().union(*samples)):
        points = [s[key] for s in samples if key in s]
        result["usage"][key] = dict(n=len(points), mean=round(statistics.mean(points), 2), peak=round(max(points), 2))
    if requests:
        ids = {r["metadata"]["name"] for r in requests}
        return collect(ids, result)
    print(json.dumps(result), flush=True)
    return set()


def collect(ids, result):
    # Keep a fixed sampling interval, then wait for the same attempts to drain.
    end = time.monotonic() + 180
    while True:
        receipts = [r for r in get(NS, "iacstackrunrequests")["items"] if r["metadata"]["name"] in ids]
        finished = [r for r in receipts if r.get("status", {}).get("phase") == "Succeeded" and
                    r["status"]["reason"] == "NoChanges" and r["status"]["closure"] == "Confirmed"]
        result.setdefault("at_window_end", len(finished))
        if (len(finished) == COUNT or time.monotonic() >= end or
                all(r.get("status", {}).get("finishedAt") for r in receipts)):
            break
        time.sleep(5)
    result["completed"] = len(finished)
    result["failed_or_pending"] = COUNT - len(finished)
    if finished:
        lag = sorted(stamp(r["status"]["startedAt"]) - stamp(r["metadata"]["creationTimestamp"])
                     for r in finished)
        duration = max(stamp(r["status"]["finishedAt"]) for r in finished) - min(
            stamp(r["metadata"]["creationTimestamp"]) for r in receipts)
        result.update(p50=statistics.median(lag), p95=lag[math.ceil(len(lag) * .95) - 1],
                      span=duration, per_minute=round(60 * len(finished) / duration, 2) if duration > 0 else None)
    print(json.dumps(result), flush=True)
    bound = [r["status"]["workflow"] for r in finished]
    require(len(bound) == COUNT and len({w["uid"] for w in bound}) == COUNT)
    require(all(w["namespace"] == NS and w["name"] and w["uid"] for w in bound))
    return {(w["name"], w["uid"]) for w in bound}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", required=True)
    parser.add_argument("--source", required=True, help="OnDemand stack from typed-event")
    args = parser.parse_args()
    guard(args.cluster)
    require(re.fullmatch(r"typed-event(-[a-z0-9]+)?", args.source))
    base = get(NS, "iacstack", args.source)
    require(base["spec"]["reconciliation"]["mode"] == "OnDemand" and
            base["spec"]["workflowRef"]["name"].startswith("typed-inputs") and
            base["status"]["execution"]["integration"]["engine"] == "tekton")
    prefix = "queue-" + secrets.token_hex(3) + "-"
    stacks = [dict(apiVersion=base["apiVersion"], kind="IaCStack", spec=copy.deepcopy(base["spec"]),
                   metadata=dict(namespace=NS, name=prefix + str(i))) for i in range(COUNT)]
    submit(stacks)
    time.sleep(10)
    observed = [o["metadata"] for o in get(NS, "iacstacks")["items"] if o["metadata"]["name"].startswith(prefix)]
    require(len(observed) == COUNT)
    window(args.cluster, "idle", [])
    compare(args.cluster, prefix, observed, set(), ("a","b"))


def compare(cluster, prefix, observed, workflows, batches):
    for batch in batches:
        items = [dict(apiVersion="iacstack.io/v1alpha1", kind="IaCStackRunRequest",
                      metadata=dict(namespace=NS, name=m["name"] + "-" + batch),
                      spec=dict(stackRef=dict(name=m["name"], uid=m["uid"], generation=m["generation"],
                                              revisionAnnotation=""))) for m in observed]
        workflows.update(window(cluster, batch, items))
    actual = {(r["metadata"]["name"], r["metadata"]["uid"]) for r in get(NS, "pipelineruns")["items"]
              if r["metadata"].get("annotations", {}).get("iacstack.io/stack", "").startswith(prefix)}
    require(actual == workflows and len(actual) == 2 * COUNT)
    print("PASS 24 distinct read-only fixture plans, no extra PipelineRun")


if __name__ == "__main__":
    main()
