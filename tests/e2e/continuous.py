"""One Continuous stack. Exercise the real Argo claim and Terraform provider in Kind."""

from argparse import Namespace
from contextlib import contextmanager
import json
from pathlib import Path
import sys

from run import BASELINE, CHANGE, STACKS, TARGET, Lab, configmap, independent_template, require_cidr

NAME = "continuous-request"
RESOURCE = "iacstackrunrequest"


@contextmanager
def checkpoint(name):
    label = f"case={name} engine=argo binary=terraform child=Workflow check="
    try:
        yield
    except Exception as exc:
        frame = exc.__traceback__
        line = 0
        while frame:
            if frame.tb_frame.f_code.co_filename == __file__ and frame.tb_frame.f_code.co_name != "checkpoint":
                line = frame.tb_lineno
            frame = frame.tb_next
        print("FAIL", label + f"line_{line}", flush=True)
        raise
    print("PASS", label + "verified", flush=True)


def submit(lab, name, overrides=None, denied=False):
    meta = lab.stack(NAME)["metadata"]
    spec = {"stackRef": {key: meta[key] for key in ("name", "uid", "generation")}}
    if overrides:
        spec["runtimeOverrides"] = overrides
    obj = {"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackRunRequest",
           "metadata": {"namespace": STACKS, "name": name}, "spec": spec}
    actor = ("--as=system:serviceaccount:default:default",) if denied else ()
    result = lab.kubectl(*actor, "create", "-f", "-", "-o", "json", data=json.dumps(obj), check=not denied)
    if denied:
        assert result.returncode and "Forbidden" in result.stderr and "iacstackrunrequests" in result.stderr
        assert lab.get(STACKS, RESOURCE, name, missing=True) is None
        return None
    return json.loads(result.stdout)["metadata"]


def wait_phase(lab, ticket, phase):
    def read():
        current = lab.get(STACKS, RESOURCE, ticket["name"])
        assert current["metadata"]["uid"] == ticket["uid"]
        status = current.get("status", {})
        if status.get("phase") == phase:
            return status
        assert status.get("phase") not in {"Failed", "Succeeded", "Blocked", "Cancelled", "Rejected", "Expired"}
    return lab.wait(phase, read)


def wait_claim(lab, ticket):
    def read():
        status = lab.stack(NAME)["status"]
        run = status.get("execution", {})
        if run.get("runRequest", {}).get("uid") != ticket["uid"]:
            return None
        assert not (run.get("finishedAt") or run.get("observationEndedAt")), "Execution ended before claim"
        claim = status.get("claim")
        if claim:
            assert claim["workflow"] == run["workflow"] and claim["intentHash"] == run["intentHash"]
            return run
    return lab.wait("technical claim", read)


def exercise(lab):
    with checkpoint("admission"):
        # The shared fixture calls its private script with "mutate". Keep that
        # command intact, but register this lab's native apply task under a
        # recognized diagnostic role. Arbitrary template names stay private.
        template = independent_template("iacstack-claim", True, lab.runner_image, lab.args.engine)
        tasks = template["spec"]["templates"]
        task = next(entry for entry in tasks if entry["name"] == "mutate")
        assert task["container"]["args"] == ["mutate"]
        task["name"] = "apply"
        tasks[0]["steps"][-1][0] = {"name": "apply", "template": "apply"}
        lab.apply(template)
        lab.new(NAME, workflow="iacstack-claim", inputs={"cidr": BASELINE, "second": "false"},
                allowedOverrides={"cidr": {"enum": [BASELINE, CHANGE]}, "second": {"enum": ["true", "false"]}})
        base = lab.terminal(NAME, "Ready", reason="Verified")
        original = lab.config_uid(NAME)
        assert base["sequence"] == 1
        submit(lab, "unauthorized", denied=True)
        invalid = submit(lab, "invalid-key", {"event_source": "never-echo-this-value"})
        rejection = wait_phase(lab, invalid, "Rejected")
        assert rejection["closure"] == "NotStarted" and rejection["reason"] == "InvalidOverrides"
        assert "runtimeOverrides.event_source" in rejection["message"]
        assert "never-echo-this-value" not in json.dumps(rejection)
        assert len(lab.workflows(NAME)) == 1

    with checkpoint("before-claim"):
        lab.control(NAME, "fail")
        failed = wait_phase(lab, submit(lab, "before-claim"), "Failed")
        assert failed["closure"] == "Confirmed" and failed["sequence"] == 2
        run = lab.execution(NAME)
        assert run["workflowUID"] == failed["workflow"]["uid"] and run["trigger"] == "RunRequest"
        assert run["failedStep"] == "apply" and run["exitCode"] == 1
        assert run["failureWorkflowUID"] == run["workflowUID"]
        native = lab.active_workflow(NAME)
        assert native["metadata"]["uid"] == run["workflowUID"]
        node = native["status"]["nodes"][run["failedNodeID"]]
        assert node["templateName"] == "apply" and node["outputs"]["exitCode"] == "1"
        assert not lab.stack(NAME)["status"].get("claim")
        require_cidr(lab, NAME, BASELINE)

    with checkpoint("exclusive"):
        # The second object conflicts only after Terraform writes the first.
        other = NAME + "-second"
        lab.apply(configmap(other, TARGET, {"owner": "blocker"}))
        blocker = lab.config_uid(other)
        lab.control(NAME, "hold")
        active = submit(lab, "partial", {"cidr": CHANGE, "second": "true"})
        current = wait_claim(lab, active)
        assert current["sequence"] == 3 and current["runRequest"]["uid"] == active["uid"]
        queued = submit(lab, "concurrent")
        assert wait_phase(lab, queued, "WaitingForExecution")["reason"] == "StackBusy"
        lab.patch(NAME, reconciliation={"driftCheckInterval": "1h"})
        assert wait_phase(lab, queued, "Rejected")["reason"] == "DefinitionChanged"
        assert lab.execution(NAME)["workflowUID"] == current["workflowUID"]
        assert len(lab.workflows(NAME)) == 3
        require_cidr(lab, NAME, BASELINE)

    with checkpoint("partial"):
        lab.control(NAME, "run")
        uncertain = wait_phase(lab, active, "Blocked")
        assert uncertain["reason"] == "OutcomeUncertain" and uncertain["closure"] == "Unknown"
        assert "finishedAt" not in uncertain and uncertain["workflow"]["uid"] == current["workflowUID"]
        require_cidr(lab, NAME, CHANGE)
        assert lab.config_uid(other) == blocker and lab.config_uid(NAME) == original
        lab.rollout_controller()
        lab.wait("no replay", lambda: lab.reason(NAME) == "OutcomeUncertain")
        assert len(lab.workflows(NAME)) == 3 and lab.execution(NAME).get("retryEligible") is not True
        require_cidr(lab, NAME, CHANGE)

    with checkpoint("recovery"):
        # A reviewed new definition is a different intent. Never retry the uncertain request.
        lab.kubectl("-n", TARGET, "delete", "configmap", other, "--wait=true")
        updated = "10.83.0.0/16"
        lab.patch(NAME, inputs={"cidr": updated}, reconciliation={"driftCheckInterval": None})
        recovered = lab.terminal(NAME, "Ready", after=3, reason="Verified")
        assert recovered["sequence"] == 4 and recovered["trigger"] == "GitOps"
        assert lab.config_uid(NAME) == original and len(lab.workflows(NAME)) == 4
        assert wait_phase(lab, active, "Blocked") == uncertain
        require_cidr(lab, NAME, updated)

    with checkpoint("direct-drift"):
        lab.external_change(NAME)
        lab.patch(NAME, reconciliation={"driftCheckInterval": "15s"})
        drift = lab.terminal(NAME, "Ready", after=4, reason="Verified")
        assert drift["sequence"] == 5 and drift["trigger"] == "DriftCheck" and drift["drift"]
        assert lab.stack(NAME)["status"]["claim"]["workflow"] == drift["workflow"]
        lab.patch(NAME, reconciliation={"driftCheckInterval": None})
        assert lab.config_uid(NAME) == original
        require_cidr(lab, NAME, updated)


def main(folder):
    if not __debug__:
        raise SystemExit("Assertions required")
    lab = Lab(Namespace(diagnostics=Path(folder), scenario=["continuous"], engine="terraform",
                        timeout=360, keep_cluster=False, cluster_prefix="iacstack-continuous"))
    try:
        with checkpoint("setup"):
            lab.setup()
        exercise(lab)
    finally:
        with checkpoint("cleanup"):
            lab.cli_dir.cleanup()
            lab.close()


if __name__ == "__main__":
    main(sys.argv[1])
