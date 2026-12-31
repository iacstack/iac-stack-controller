"""Guarded, exclusive 0.9 -> 0.8.7 transition. Input is reviewed 0.8.7 values on stdin."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

BASE = ("iacstacks", "iacstackclaims", "iacstackapprovals", "iacstackcheckrequests",
        "iacstackreconcilerequests", "iacstackretryrequests", "iacstackrunrequests")
PARENTS = "iacstackcompositions"
VERSIONS = {"v1alpha1", "v1beta1"}
TERMINAL = {"Succeeded", "Failed", "Blocked", "Rejected", "Cancelled", "Expired"}


class Refusal(Exception):
    pass


def require(ok, cause):
    if not ok:
        raise Refusal(cause)


def chart_digest(root):
    doc = (root / "Chart.yaml").read_text()
    require(re.search(r"(?m)^name: iacstack-controller$", doc) and
            re.search(r"""(?m)^version: ['"]?0\.8\.7['"]?$""", doc), "unexpected chart")
    digest = sha256()
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), "unverified chart link")
        if path.is_file():
            digest.update(str(path.relative_to(root)).encode() + b"\0" + sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def compatible(stack):
    meta = stack["metadata"]
    spec, state = stack["spec"], stack.get("status", {})
    require(not any(k.startswith("iacstack.io/composition-") for k in meta.get("annotations", {}))
            and not meta["name"].startswith("iacsc-"), "composition child needs transfer")
    require(set(meta.get("finalizers", [])) <= {"iacstack.io/iacstack-cleanup"}, "unknown finalizer")
    require(not any("checkOutputKeys" in d for d in spec.get("dependsOn", [])), "remove output filters")
    require(not {"executionHistory", "outputContractV2", "dependencyImpactV2"}.intersection(state),
            "unrepresentable status")
    evidence = state.get("outputEvidence", {})
    require(not any(evidence.get(k) for k in ("delivery", "dispatchPending", "after"))
            and evidence.get("dispatchReason") != "DeliveryUnknown", "undrained delivery")
    run, check, claim = (state.get(k, {}) for k in ("execution", "check", "claim"))
    require(not check or check.get("phase") in TERMINAL and check.get("closure") in ("Confirmed", "NotStarted"),
            "unresolved Check")
    require(not run or run.get("closure") == "Confirmed" and run.get("workflowUID") and run.get("finishedAt")
            and not run.get("cancelling") and not run.get("composition") and not run.get("historyRecorded")
            and run.get("reason") != "OutcomeUncertain", "unresolved execution")
    require(not claim or claim.get("uid") and claim["workflowUID"] == run["workflowUID"]
            and claim["workflow"] == run["workflow"] and claim["intentHash"] == run["intentHash"],
            "unresolved claim")


def inspect(args, read):
    versions = {}

    def note(group, obj):
        m = obj["metadata"]
        key = "/".join((group, m.get("namespace", ""), m["name"]))
        require(key not in versions and m["uid"] and m["resourceVersion"] and not m.get("deletionTimestamp"),
                "invalid or changing identity")
        versions[key] = (m["uid"], m["resourceVersion"])

    def listing(path):
        response = read(path)
        require(not response["metadata"].get("continue") and isinstance(response["items"], list),
                "incomplete inventory")
        return response["items"]

    spaces = listing("/api/v1/namespaces")
    for ns in spaces:
        note("namespace", ns)
    require(versions["namespace//kube-system"][0] == args.cluster_uid and
            "namespace//" + args.namespace in versions, "wrong cluster or release namespace")
    dep = read(f"/apis/apps/v1/namespaces/{args.namespace}/deployments/{args.release}")
    note("deployment", dep)
    annotations = dep["metadata"]["annotations"]
    require(annotations["meta.helm.sh/release-name"] == args.release and
            annotations["meta.helm.sh/release-namespace"] == args.namespace, "wrong installation")
    observed = dep["status"]
    require(dep["spec"]["replicas"] == 0 and observed.get("replicas", 0) == 0 and
            observed["observedGeneration"] == dep["metadata"]["generation"], "pause controller writers")
    crds = {o["spec"]["names"]["plural"]: o for o in listing("/apis/apiextensions.k8s.io/v1/customresourcedefinitions")
            if o["spec"]["group"] == "iacstack.io"}
    require(set(BASE) <= crds.keys() <= set(BASE) | {PARENTS}, "unknown or missing API")
    stacks = {}
    for name in [PARENTS, *BASE]:
        if name not in crds:
            continue
        crd = crds[name]
        note("crd", crd)
        served = crd["spec"]["versions"]
        require({v["name"] for v in served if v["served"]} == ({"v1alpha1"} if name == PARENTS else VERSIONS)
                and [v["name"] for v in served if v["storage"]] == ["v1alpha1"]
                and crd["status"]["storedVersions"] == ["v1alpha1"]
                and any(c["type"] == "Established" and c["status"] == "True" for c in crd["status"]["conditions"]),
                "incompatible served or storage versions")
        # Same persisted objects through both served versions. Do not accept
        # a partial LIST, conversion disagreement or a concurrent revision.
        rows = listing("/apis/iacstack.io/v1alpha1/" + name)
        require(name != PARENTS or not rows, "composition still present")
        if name != PARENTS:
            beta = listing("/apis/iacstack.io/v1beta1/" + name)
            def view(items):
                return sorted((o["metadata"]["uid"], o["metadata"]["resourceVersion"],
                               o["spec"], o.get("status")) for o in items)
            require(view(rows) == view(beta), "served versions disagree")
        for row in rows:
            note(name, row)
            meta, state = row["metadata"], row.get("status", {})
            require("namespace//" + meta["namespace"] in versions, "unknown namespace")
            if name == "iacstacks":
                compatible(row)
                stacks[meta["uid"]] = row
                continue
            require(not meta.get("finalizers"), "unowned finalizer")
            if name == "iacstackclaims":
                spec = row["spec"]
                source = stacks[spec["stackRef"]["uid"]]
                run = source["status"]["execution"]
                require(source["metadata"]["namespace"] == meta["namespace"] and
                        source["metadata"]["name"] == spec["stackRef"]["name"] and
                        (run["workflowUID"] != spec["workflowUID"] or
                         source["status"]["claim"]["uid"] == meta["uid"]), "unmatched claim")
            if name.endswith("requests"):
                require(state.get("phase") in TERMINAL and state.get("closure") not in ("Active", "Unknown")
                        and row["spec"].get("upstream", {}).get("version") != "v2"
                        and "deliveryUID" not in state, "drain requests and V2 references")
    return dict(objects=versions, chart=chart_digest(args.chart))


def transition(args, read, invoke, values):
    require(args.exclusive and values.strip(), "exclusive pause and compatible values required")
    first = inspect(args, read)
    with os.fdopen(os.open(args.receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as output:
        json.dump(first, output, sort_keys=True)
    require(first == inspect(args, read), "revision changed")
    return invoke(["helm", "upgrade", args.release, str(args.chart.resolve()), "--kube-context", args.context,
                   "-n", args.namespace, "--reset-values", "--wait", "-f", "-"], input=values).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("cluster-uid", "context", "namespace", "release", "receipt"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--chart", required=True, type=Path)
    p.add_argument("--exclusive", action="store_true", help="attest all other writers remain paused through upgrade")
    args = p.parse_args()
    def read(path):
        return json.loads(subprocess.run(["kubectl", "--context", args.context, "--request-timeout=30s",
                                         "get", "--raw", path], capture_output=True, check=True).stdout)
    try:
        require(all(re.fullmatch("[a-z0-9][a-z0-9-]{0,62}", x) for x in (args.namespace, args.release)),
                "invalid installation")
        return transition(args, read, subprocess.run, sys.stdin.buffer.read())
    except Refusal as error:
        cause = str(error)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        cause = "cannot verify complete inventory or identity"
    print("Downgrade refused:", cause, "— keep the compatible controller and resolve before retry.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
