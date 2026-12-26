"""Exercise the native typed-inputs fixtures in an already provisioned private Kind lab."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlparse

import yaml


EXAMPLES = Path(__file__).resolve().parents[4] / "examples/typed-inputs"
CASES = ("values", "empty", "omitted", "wrong-type", "event")


def require(ok):
    if not ok:
        raise AssertionError()


def call(*args, data=None, expected=0, timeout=45):
    result = subprocess.run(["kubectl", *args], text=True, encoding="utf-8", capture_output=True,
                            input=data, timeout=timeout)
    require(result.returncode == expected)
    return result.stdout


def get(ns, kind, *names):
    return json.loads(call("-n", ns, "get", kind, *names, "-o", "json"))


def create(doc):
    return json.loads(call("-n", doc["metadata"]["namespace"], "create", "-f", "-", "-o", "json",
                           data=json.dumps(doc)))


def guard(cluster):
    require(re.fullmatch(r"iacstack-json-070-[a-z0-9-]+", cluster))
    config = os.environ.get("KUBECONFIG", "")
    require(config and os.pathsep not in config and Path(config).is_file())
    require(call("config", "current-context").strip() == "kind-" + cluster)
    server = urlparse(call("config", "view", "--minify", "-o", "jsonpath={.clusters[0].cluster.server}"))
    require(server.scheme == "https" and server.hostname in {"127.0.0.1", "localhost", "::1"})
    require(call("get", "nodes", "-o", "name").strip() == "node/" + cluster + "-control-plane")


def prepare(engine, image, suffix):
    doc = yaml.safe_load((EXAMPLES / (engine + ".yaml")).read_text(encoding="utf-8"))
    doc["metadata"]["name"] += suffix
    spec = doc["spec"]
    if image:
        require(re.fullmatch(r"[a-z0-9./:_-]+(?:@sha256:[a-f0-9]{64})?", image))
        steps = ([spec["templates"][0]["container"]] if engine == "argo" else
                 [step for task in spec["tasks"] for step in task["taskSpec"]["steps"]])
        for step in steps:
            step["image"] = image
            require(step["imagePullPolicy"] == "Never")
    base = yaml.safe_load((EXAMPLES / "stack.yaml").read_text(encoding="utf-8"))
    base["metadata"]["namespace"] = "typed-" + engine
    base["spec"]["workflowRef"]["name"] = doc["metadata"]["name"]
    digest = hashlib.sha256((EXAMPLES / "main.tf").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    require(base["spec"]["sourceRef"]["version"] == digest)
    return doc, base


def scenario(base, case, suffix):
    doc = copy.deepcopy(base)
    doc["metadata"]["name"] = "typed-" + case + suffix
    spec = doc["spec"]
    if case == "empty":
        spec["inputs"] = {}
    elif case == "omitted":
        del spec["inputs"]
    elif case == "wrong-type":
        spec["inputs"]["replicas"] = "0"
    return doc


def canonical(value):
    # Python compares False == 0, so compare typed JSON representations.
    return json.dumps(value, sort_keys=True, allow_nan=False)


def completed(ns, name, uid):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        stack = get(ns, "iacstack", name)
        require(stack["metadata"]["uid"] == uid)
        status = stack.get("status", {})
        run = status.get("execution", {})
        require(not status.get("claim") and not run.get("grant") and not run.get("authorization"))
        require(run.get("closure") != "Unknown" and run.get("sequence", 1) == 1)
        if run.get("closure") == "Confirmed":
            require(run.get("finishedAt"))
            return stack
        time.sleep(3)
    raise TimeoutError()


def verify_preview(native, run):
    # The new profile has exactly one producer. "preview" is a platform name,
    # while the durable receipt and CLI identify its contractual role as plan.
    definition, = native["spec"]["pipelineSpec"]["tasks"]
    child, = native["status"]["childReferences"]
    require(definition["name"] == child["pipelineTaskName"] == "preview" and child["kind"] == "TaskRun")
    task = get(native["metadata"]["namespace"], "taskruns.tekton.dev", child["name"])
    require(run["children"] == {"plan": task["metadata"]["uid"]})
    require(native["metadata"]["uid"] == run["workflowUID"])
    require(any(ref.get("controller") and ref["uid"] == run["workflowUID"]
                for ref in task["metadata"]["ownerReferences"]))
    params = {p["name"]: p["value"] for p in task["spec"]["params"]}
    require(params["iacstack-contract-role"] == "v1.plan" and params["uid"] == run["workflowUID"])
    require(params["intent"] == native["spec"]["params"][0]["value"])


def verify(engine, template, doc, negative):
    ns, name = doc["metadata"]["namespace"], doc["metadata"]["name"]
    uid = create(doc)["metadata"]["uid"]
    stack = completed(ns, name, uid)
    status = stack["status"]
    run = status["execution"]
    actual = run["intent"]
    expected = canonical(doc["spec"].get("inputs", {}))
    require(canonical(stack["spec"].get("inputs", {})) == canonical(doc["spec"].get("inputs", {})))
    require(actual["uid"] == uid and canonical(actual["inputs"]) == expected)
    binding = run["integration"]
    require(binding["registration"]["templateUID"] == template["metadata"]["uid"])
    execution_ns = template["metadata"]["namespace"]
    require(binding["namespace"] == execution_ns and binding["serviceAccountName"] == "typed-inputs")
    resource = "workflows.argoproj.io" if engine == "argo" else "pipelineruns.tekton.dev"
    native = get(execution_ns, resource, run["workflow"])
    require(native["metadata"]["uid"] == run["workflowUID"])
    body = native["spec"]
    if engine == "argo":
        params = body["arguments"]["parameters"]
        require(body["entrypoint"] == "plan" and len(body["templates"]) == 1)
    else:
        params = body["params"]
        verify_preview(native, run)
    param, = params
    require(param["name"] == "intent")
    wire = json.loads(param["value"])
    require(wire["intentHash"] == run["intentHash"] and canonical(wire["intent"]) == canonical(actual))
    view = json.loads(call("iacstack", "status", name, "-n", ns, "-o", "json"))["execution"]
    require(view["workflowUID"] == run["workflowUID"] and view["engine"] == engine)
    require(view["sequence"] == 1 and view["closure"] == "Confirmed")
    if negative:
        require(run["reason"] == "ExecutionFailed" and view["failedStep"] == "plan")
        require(view["exitCode"] == 23)
    else:
        require(run["reason"] == "NoChanges" and status["result"]["outcome"] == "NoChanges")
        require(status["resolvedSource"]["reference"] == doc["spec"]["sourceRef"]["version"])
        require(status["resolvedSource"]["binding"] == "local:typed-inputs:" + uid)
    require(not get(ns, "iacstackclaims")["items"] and not get(ns, "iacstackapprovals")["items"])


def event(engine, base, suffix):
    # Exercise kubectl plugin admission, the Kubernetes object, controller
    # snapshot and the same real file-based plan, without another base plan.
    doc = scenario(base, "event", suffix)
    ns, name = doc["metadata"]["namespace"], doc["metadata"]["name"]
    spec = doc["spec"]
    spec["reconciliation"]["mode"] = "OnDemand"
    changed = {"settings": {"nested": [False, "007", 0]}, "replicas": 2, "enabled": True}
    spec["allowedOverrides"] = {key: {"enum": [value]} for key, value in changed.items()}
    uid = create(doc)["metadata"]["uid"]
    request = "event" + suffix
    args = ["iacstack", "run", name, "-n", ns, "--name", request, "-o", "json"]
    for key, value in changed.items():
        args.extend(["--input-json", key + "=" + json.dumps(value, separators=(",", ":"))])
    result = json.loads(call(*args))
    require(result["submission"] == "Created")
    replay = json.loads(call(*args))
    require(replay["submission"] == "Existing" and replay["uid"] == result["uid"])
    call("-n", ns, "wait", "iacstackrunrequest/" + request, "--for=jsonpath={.status.phase}=Succeeded",
         "--timeout=180s", timeout=200)
    receipt = get(ns, "iacstackrunrequest", request)
    require(receipt["metadata"]["uid"] == result["uid"])
    require(receipt["status"]["reason"] == "NoChanges" and receipt["status"]["closure"] == "Confirmed")
    require(canonical(receipt["spec"]["runtimeOverrides"]) == canonical(changed))
    run = completed(ns, name, uid)["status"]["execution"]
    require(run["trigger"] == "RunRequest" and run["runRequest"]["uid"] == result["uid"])
    require(run["workflowUID"] == receipt["status"]["workflow"]["uid"])
    require(canonical(run["intent"]["inputs"]) == canonical({**spec["inputs"], **changed}))
    require(canonical(run["baseIntent"]["inputs"]) == canonical(spec["inputs"]))
    if engine == "tekton":
        verify_preview(get(ns, "pipelineruns.tekton.dev", run["workflow"]), run)
    require(not get(ns, "iacstackclaims")["items"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", required=True)
    parser.add_argument("--engine", choices=["argo", "tekton"], required=True)
    parser.add_argument("--image")
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--suffix", default="", help="Short unique suffix for a targeted retest")
    args = parser.parse_args()
    engine = args.engine
    binary, child = ("terraform", "Workflow") if engine == "argo" else ("tofu", "TaskRun")
    case = "setup"
    try:
        guard(args.cluster)
        require(re.fullmatch(r"[a-z0-9]{0,12}", args.suffix))
        suffix = "-" + args.suffix if args.suffix else ""
        doc, base = prepare(engine, args.image, suffix)
        ns = base["metadata"]["namespace"]
        subject = "system:serviceaccount:" + doc["metadata"]["namespace"] + ":typed-inputs"
        require(call("-n", ns, "auth", "can-i", "create", "iacstackclaims.iacstack.io",
                     "--as=" + subject, expected=1).strip() == "no")
        template = create(doc)
        for case in args.case or CASES:
            if case == "event":
                event(engine, base, suffix)
            else:
                verify(engine, template, scenario(base, case, suffix), case == "wrong-type")
            print(f"PASS case=typed-{case} engine={engine} binary={binary} child={child} check=plan", flush=True)
    except Exception as exc:
        trace = exc.__traceback__
        line = 0
        while trace:
            if trace.tb_frame.f_code.co_filename == __file__ and trace.tb_frame.f_code.co_name != "require":
                line = trace.tb_lineno
            trace = trace.tb_next
        print(f"FAIL case=typed-{case} engine={engine} binary={binary} child={child} check=line_{line}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
