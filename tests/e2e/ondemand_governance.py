"""Test-only individual-request overlay on the original saved-plan OPA fixture."""
import copy
import hashlib
import json
from pathlib import Path
import re

import yaml

from run import BASELINE, CHANGE, STACKS, TARGET, WORKFLOWS, configmap, require, review_plan

ALIAS = "iacstack-ondemand-governed"
STACK = "individual-governed"
DENIED = "192.168.0.0/16"
TERMINAL = {"Succeeded", "Failed", "Blocked", "Rejected", "Cancelled", "Expired"}
CHECKPOINTS = ("idle", "allow", "deny", "reject", "reject-replay-and-approve", "approval-replay-and-reject", "nochanges")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def target_snapshot(target):
    require(target is not None, "Expected the managed target to exist.")
    return {"uid": target["metadata"]["uid"], "resourceVersion": target["metadata"]["resourceVersion"],
            "dataHash": digest(target.get("data", {}))}


def workflow_outputs(workflow):
    parameters = workflow.get("status", {}).get("outputs", {}).get("parameters", [])
    outputs = {item["name"]: item.get("value", "") for item in parameters}
    require(len(outputs) == len(parameters), "Ambiguous duplicate workflow outputs.")
    return outputs


def workflow_registration(config):
    """Copy the original authorization contract under one test-only alias."""
    originals = [item for item in config["workflows"] if item["name"] == "iacstack"]
    require(len(originals) == 1, "Expected one original governed registration.")
    alias = copy.deepcopy(originals[0])
    alias["name"] = ALIAS
    alias["templateRef"] = {"name": ALIAS}
    alias["parameters"]["output"]["approvalRequest"] = "approval-request"
    return alias


def register_workflow(config):
    """Register before bootstrap so Helm owns the immutable configuration."""
    configured = copy.deepcopy(config)
    require(not any(item["name"] == ALIAS for item in configured["workflows"]), "Duplicate governance alias.")
    configured["workflows"].append(workflow_registration(configured))
    return configured


def assert_binding(request, workflow, stack, base):
    status = request.get("status", {})
    execution = stack.get("status", {}).get("execution", {})
    parameters = {item["name"]: item.get("value", "") for item in workflow["spec"]["arguments"]["parameters"]}
    envelope = json.loads(parameters["intent"])
    ref = {"name": request["metadata"]["name"], "uid": request["metadata"]["uid"],
           "baseIntentHash": status.get("baseIntentHash"), "overridesHash": status.get("overridesHash")}
    precondition = {"name": base["metadata"]["name"], "uid": base["metadata"]["uid"],
                    "generation": base["metadata"]["generation"],
                    "revisionAnnotation": base["metadata"].get("annotations", {}).get("iacstack.io/revision", "")}
    require(request["spec"]["stackRef"] == precondition == status.get("stackRef"),
            "Request/observed preconditions differ from the frozen base definition.")
    require(ref["uid"] and workflow["metadata"].get("uid"), "Request/Workflow UID is missing.")
    require(status.get("workflow") == {"name": workflow["metadata"]["name"], "namespace": WORKFLOWS,
                                      "uid": workflow["metadata"]["uid"]}, "Request points at another Workflow.")
    for name in ("baseIntentHash", "overridesHash", "intentHash"):
        require(re.fullmatch(r"[0-9a-f]{64}", status.get(name, "")), "Missing/invalid request digest: " + name)
    require(execution.get("workflow") == workflow["metadata"]["name"]
            and execution.get("workflowUID") == workflow["metadata"]["uid"], "Stack attempt UID differs.")
    require(envelope.get("workflow") == workflow["metadata"]["name"]
            and envelope.get("intentHash") == status["intentHash"] == execution.get("intentHash"),
            "Effective intent identity differs.")
    require(envelope["intent"].get("runRequest") == ref == execution.get("runRequest"),
            "Individual request was omitted/substituted in the effective envelope.")
    require(execution.get("baseIntent", {}).get("inputs") == base["spec"]["inputs"], "Frozen base inputs were lost.")
    expected = {**base["spec"]["inputs"], **request["spec"].get("runtimeOverrides", {})}
    require(envelope["intent"]["inputs"] == expected, "The workflow did not receive frozen effective inputs.")
    require(envelope["intent"]["uid"] == base["metadata"]["uid"]
            and envelope["intent"]["generation"] == base["metadata"]["generation"], "Stack definition binding differs.")
    require(stack["spec"] == base["spec"] and stack["metadata"]["generation"] == base["metadata"]["generation"],
            "The request changed the base definition.")
    return envelope


def assert_steps(workflow, *, applied):
    require(workflow.get("status", {}).get("phase") == "Succeeded", "Functional result lacks native success.")
    nodes = list(workflow.get("status", {}).get("nodes", {}).values())
    require(nodes, "Empty node status is not execution evidence.")
    for name in ("plan", "opa", "decision", "authorize"):
        matches = [node for node in nodes if node.get("displayName") == name]
        require(len(matches) == 1 and matches[0].get("type") == "Pod"
                and matches[0].get("phase") == "Succeeded", "Missing successful real stage: " + name)
    for name in ("apply", "verify"):
        matches = [node for node in nodes if node.get("displayName") == name]
        require(len(matches) == 1, "Missing/ambiguous effect stage: " + name)
        if applied:
            require(matches[0].get("type") == "Pod" and matches[0].get("phase") == "Succeeded",
                    "The approved effect did not execute exactly one successful " + name + " Pod.")
        else:
            require(matches[0].get("phase") in ("Skipped", "Omitted") and matches[0].get("type") != "Pod",
                    "The denied/no-change path executed or lacked a positive skipped " + name + " stage.")


def assert_unclaimed(stack, workflow):
    execution = stack.get("status", {}).get("execution", {})
    require(not execution.get("authorization"), "The non-authorized attempt has a technical grant.")
    require(stack.get("status", {}).get("claim", {}).get("workflow") != workflow["metadata"]["name"],
            "The non-authorized attempt acquired a claim.")


def assert_accepted_decision(stack, workflow, record, plan_id):
    require(record["metadata"].get("uid"), "The decision record has no UID.")
    require(record["spec"]["workflowUID"] == workflow["metadata"]["uid"] and record["spec"]["planID"] == plan_id,
            "The decision record belongs to an old Workflow/plan.")
    expected = {"recordUID": record["metadata"]["uid"], "recordName": record["metadata"]["name"],
                "workflowUID": workflow["metadata"]["uid"], "planID": plan_id,
                "nodeID": record["spec"]["nodeID"], "decision": record["spec"]["decision"]}
    require(stack.get("status", {}).get("execution", {}).get("acceptedApproval") == expected,
            "The accepted decision is not the new current immutable record.")


def managed_template(original):
    """Keep the original plan/OPA/apply flow; add only a managed review announcement."""
    template = {"apiVersion": original["apiVersion"], "kind": original["kind"],
                "metadata": {"name": ALIAS, "namespace": WORKFLOWS}, "spec": copy.deepcopy(original["spec"])}
    spec = template["spec"]
    spec["volumes"].append({"name": "individual-review", "configMap": {"name": "individual-review"}})
    templates = {item["name"]: item for item in spec["templates"]}
    apply_env = list(templates["apply"]["container"].get("env", []))
    require(not any(item["name"] == "IACSTACK_WORKFLOW_UID" for item in apply_env), "Unexpected fixture UID contract.")
    templates["apply"]["container"]["env"] = [*apply_env, {"name": "IACSTACK_WORKFLOW_UID", "value": "{{workflow.uid}}"}]
    steps = templates["execute"]["steps"]
    index = next(i for i, group in enumerate(steps) if group[0]["name"] == "approval")
    steps.insert(index, [{"name": "approval-request", "template": "individual-review",
                          "when": "{{steps.decision.outputs.parameters.decision}} == RequireApproval",
                          "arguments": {"parameters": [{"name": "plan-hash", "value": "{{steps.plan.outputs.parameters.plan-hash}}"}]}}])
    approval = steps[index + 1][0]
    approval["arguments"] = {"parameters": [{"name": "iacstack-approval-request", "value":
        "{{=steps.decision.outputs.parameters.decision == 'RequireApproval' ? steps['approval-request'].outputs.parameters['approval-envelope'] : ''}}"}]}
    templates["approval"]["inputs"]["parameters"].append({"name": "iacstack-approval-request"})
    spec["templates"].append({
        "name": "individual-review", "activeDeadlineSeconds": 60,
        "inputs": {"parameters": [{"name": "plan-hash"}]},
        "container": {"image": templates["apply"]["container"]["image"], "imagePullPolicy": "IfNotPresent",
                      "command": ["bash", "/individual-review/approval-request.sh"],
                      "env": [{"name": "INTENT", "value": "{{workflow.parameters.intent}}"},
                              {"name": "WORKFLOW", "value": "{{workflow.name}}"},
                              {"name": "IACSTACK_WORKFLOW_UID", "value": "{{workflow.uid}}"},
                              {"name": "PLAN_HASH", "value": "{{inputs.parameters.plan-hash}}"}],
                      "volumeMounts": [{"name": "individual-review", "mountPath": "/individual-review", "readOnly": True}],
                      "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}},
        "outputs": {"parameters": [{"name": "approval-envelope", "globalName": "approval-request",
                                    "valueFrom": {"path": "/tmp/iacstack-approval-request"}}]},
    })
    return template


def run(lab):
    checks = {"engine": lab.args.engine, "status": "RUNNING", "activeCase": "idle",
              "scope": "Real individual envelopes; original OPA/saved-plan fixture with test-only managed review",
              "cases": {name: {"case": name, "status": "NOT_RUN"} for name in CHECKPOINTS}}

    def save():
        (lab.diagnostics / "ondemand-governance.json").write_text(json.dumps({
            **checks, "cases": list(checks["cases"].values())}, indent=2) + "\n")

    save()
    try:
        _run(lab, checks, save)
        require(all(item["status"] == "PASS" for item in checks["cases"].values()), "Incomplete governance checkpoints.")
    except Exception as error:
        checks["status"] = "FAIL"
        checks["cases"][checks["activeCase"]] = {"case": checks["activeCase"], "status": "FAIL", "exceptionClass": type(error).__name__}
        raise
    else:
        checks["status"] = "PASS"
    finally:
        save()


def _run(lab, checks, save):
    here = Path(__file__).resolve().parent
    original = lab.get(WORKFLOWS, "workflowtemplate", "iacstack")
    script = (here / "fixtures/ondemand-governance/approval-request.sh").read_text()
    config_name = lab.chart_config()
    config = yaml.safe_load(lab.get(STACKS, "configmap", config_name)["data"]["controller-config.yaml"])
    aliases = [item for item in config["workflows"] if item["name"] == ALIAS]
    require(aliases == [workflow_registration(config)], "Bootstrap did not register the exact managed governance contract.")
    # The installed CM may be immutable. Only bootstrap/Helm creates its data.
    lab.apply(configmap("individual-review", WORKFLOWS, {"approval-request.sh": script}), managed_template(original))

    reviewer = "individual-reviewer"
    lab.apply({"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": reviewer, "namespace": STACKS}},
              {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role", "metadata": {"name": reviewer, "namespace": STACKS},
               "rules": [{"apiGroups": ["iacstack.io"], "resources": ["iacstackapprovals"], "verbs": ["create"]},
                         {"apiGroups": ["iacstack.io"], "resources": ["iacstacks"], "verbs": ["get"]}]},
              {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding", "metadata": {"name": reviewer, "namespace": STACKS},
               "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": reviewer},
               "subjects": [{"kind": "ServiceAccount", "name": reviewer, "namespace": STACKS}]})
    identity = "--as=system:serviceaccount:" + STACKS + ":" + reviewer
    for verb, resource, namespace in (("patch", "workflows.argoproj.io", WORKFLOWS),
                                      ("get", "secrets", TARGET), ("delete", "iacstackapprovals", STACKS),
                                      ("create", "iacstackrunrequests", STACKS)):
        require(lab.kubectl(identity, "auth", "can-i", verb, resource, "-n", namespace, check=False).stdout.strip() == "no",
                "Reviewer received forbidden rights: " + verb + " " + resource)

    lab.new(STACK, workflow=ALIAS, reconciliation={"mode": "OnDemand"},
            allowedOverrides={"cidr": {"enum": [BASELINE, CHANGE, DENIED],
                                        "pattern": r"(10\.(81|82)\.0\.0|192\.168\.0\.0)/16", "maxLength": 18}})
    lab.wait("individual OnDemand idle", lambda: lab.reason(STACK) == "OnDemandIdle")
    base = copy.deepcopy(lab.stack(STACK))
    require(not lab.workflows(STACK) and not lab.execution(STACK)
            and lab.get(TARGET, "configmap", STACK, missing=True) is None, "OnDemand definition executed implicitly.")
    require(not any(item.get("type") == "Ready" and item.get("status") == "True"
                    for item in base.get("status", {}).get("conditions", [])), "Idle falsely claimed verified readiness.")
    checks["baseSpecHash"] = digest(base["spec"])
    checks["cases"]["idle"] = {"case": "idle", "status": "PASS", "workflowCount": 0, "targetAbsent": True}
    decisions = []

    def submit(label, cidr=None):
        current = lab.stack(STACK)
        require(current["spec"] == base["spec"], "Base changed before submission.")
        ref = {"name": STACK, "uid": base["metadata"]["uid"], "generation": base["metadata"]["generation"],
               "revisionAnnotation": base["metadata"].get("annotations", {}).get("iacstack.io/revision", "")}
        spec = {"stackRef": ref}
        if cidr is not None:
            spec["runtimeOverrides"] = {"cidr": cidr}
        document = {"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackRunRequest",
                    "metadata": {"name": "individual-" + label, "namespace": STACKS}, "spec": spec}
        lab.kubectl("create", "--validate=strict", "-f", "-", data=yaml.safe_dump(document))
        return lab.get(STACKS, "iacstackrunrequest", document["metadata"]["name"])

    def read_request(request):
        current = lab.get(STACKS, "iacstackrunrequest", request["metadata"]["name"])
        require(current["metadata"]["uid"] == request["metadata"]["uid"] and current["spec"] == request["spec"],
                "The immutable request identity/payload changed.")
        return current

    def waiting(request, before):
        def probe():
            attempt = lab.execution(STACK)
            gate = attempt.get("approval", {})
            current = read_request(request)
            return gate if (attempt.get("runRequest", {}).get("uid") == request["metadata"]["uid"]
                            and gate.get("pending") and attempt.get("approvalState") == "Pending"
                            and current.get("status", {}).get("phase") == "Running"
                            and current["status"].get("workflow", {}).get("uid") == gate.get("workflowUID")) else None
        gate = lab.wait("individual managed approval", probe)
        current = read_request(request)
        wf = lab.get(WORKFLOWS, "workflow", gate["workflow"])
        assert_binding(current, wf, lab.stack(STACK), base)
        require(gate["workflowUID"] == wf["metadata"]["uid"] and gate["planID"] == plan_hash(wf), "Gate is not bound to the saved plan.")
        require(wf["status"]["nodes"][gate["nodeID"]]["phase"] == "Running", "Managed gate is not suspended.")
        assert_unclaimed(lab.stack(STACK), wf)
        require(not any(node.get("displayName") == "apply" and node.get("type") == "Pod"
                        for node in wf["status"]["nodes"].values()), "Apply Pod exists before managed approval.")
        require(target_snapshot(lab.get(TARGET, "configmap", STACK)) == before, "Pending review changed the target.")
        review_plan(lab, gate["workflow"])
        return gate

    def plan_hash(workflow):
        matches = [node for node in workflow["status"]["nodes"].values() if node.get("displayName") == "plan"]
        require(len(matches) == 1 and matches[0].get("phase") == "Succeeded", "Saved plan stage is missing.")
        values = {p["name"]: p.get("value", "") for p in matches[0].get("outputs", {}).get("parameters", [])}
        require(re.fullmatch(r"[0-9a-f]{64}", values.get("plan-hash", "")), "Saved binary plan digest is missing.")
        return values["plan-hash"]

    def decision(gate, verdict):
        document = {"apiVersion": "iacstack.io/v1alpha1", "kind": "IaCStackApproval",
                    "metadata": {"name": gate["recordName"], "namespace": STACKS},
                    "spec": {"stack": STACK, "stackUID": base["metadata"]["uid"], "workflowUID": gate["workflowUID"],
                             "nodeID": gate["nodeID"], "planID": gate["planID"], "decision": verdict}}
        lab.kubectl(identity, "create", "--validate=strict", "-f", "-", data=yaml.safe_dump(document))
        recorded = lab.get(STACKS, "iacstackapproval", gate["recordName"])
        decisions.append(copy.deepcopy(recorded))
        return recorded

    def replay(previous, gate, before):
        # Keep the old verdict and UID binding; only name the new deterministic slot.
        stale = {"apiVersion": previous["apiVersion"], "kind": previous["kind"],
                 "metadata": {"name": gate["recordName"], "namespace": STACKS}, "spec": previous["spec"]}
        require(stale["spec"]["workflowUID"] != gate["workflowUID"], "Replay fixture reused its original gate.")
        lab.kubectl(identity, "create", "--validate=strict", "-f", "-", data=yaml.safe_dump(stale))
        lab.wait("old individual decision rejected", lambda: lab.execution(STACK).get("approvalState") == "InvalidDecision")
        wf = lab.get(WORKFLOWS, "workflow", gate["workflow"])
        require(wf["status"]["nodes"][gate["nodeID"]]["phase"] == "Running", "Old decision resumed the new gate.")
        assert_unclaimed(lab.stack(STACK), wf)
        require(target_snapshot(lab.get(TARGET, "configmap", STACK)) == before, "Replayed decision changed the target.")
        invalid = lab.get(STACKS, "iacstackapproval", gate["recordName"])
        checks.setdefault("replays", []).append({"oldDecisionUID": previous["metadata"]["uid"],
            "oldDecision": previous["spec"]["decision"], "oldWorkflowUID": previous["spec"]["workflowUID"],
            "newWorkflowUID": gate["workflowUID"], "newRequestUID": lab.execution(STACK)["runRequest"]["uid"],
            "invalidRecordUID": invalid["metadata"]["uid"], "observedState": "InvalidDecision",
            "suspendStillRunning": True, "targetUnchanged": True, "unclaimed": True})
        save()
        # Invalid deterministic records are removed only by the lab administrator.
        lab.kubectl("-n", STACKS, "delete", "iacstackapproval", gate["recordName"])
        lab.wait("new gate remains pending after invalid record cleanup",
                 lambda: lab.execution(STACK).get("approvalState") == "Pending")

    def finish(label, request, phase, outcome, policy, *, applied=False, before=None):
        def terminal_request():
            current = read_request(request)
            return current if current.get("status", {}).get("phase") in TERMINAL else None
        current = lab.wait("terminal individual request " + label, terminal_request)
        require(current["status"]["phase"] == phase and current["status"].get("finishedAt"), "Unexpected/unclosed request result.")
        wf = lab.get(WORKFLOWS, "workflow", current["status"]["workflow"]["name"])
        stack = lab.stack(STACK)
        envelope = assert_binding(current, wf, stack, base)
        assert_steps(wf, applied=applied)
        outputs = workflow_outputs(wf)
        result = json.loads(outputs["execution-result"])
        require(result["workflow"] == wf["metadata"]["name"] and result["intentHash"] == current["status"]["intentHash"]
                and result["outcome"] == outcome, "Functional result is not bound to the individual attempt.")
        progress = json.loads(outputs["execution-state"])
        require(progress.get("workflow") == wf["metadata"]["name"] and progress.get("intentHash") == envelope["intentHash"],
                "Policy progress is not bound to this effective attempt.")
        require(progress.get("details", {}).get("policyDecision") == policy, "OPA decision differs.")
        require(re.fullmatch(r"[0-9a-f]{64}", progress.get("details", {}).get("policyDigest", "")), "Policy digest is absent.")
        token = plan_hash(wf)
        claim = stack.get("status", {}).get("claim", {})
        if applied:
            authorization = json.loads(outputs["authorization-request"])
            require(authorization["workflow"] == wf["metadata"]["name"] and authorization["token"] == token
                    and authorization["intentHash"] == envelope["intentHash"], "Authorization differs from saved plan/attempt.")
            require(claim == {"workflow": wf["metadata"]["name"], "intentHash": envelope["intentHash"], "authorization": token},
                    "Individual apply lacks its exact plan-bound claim.")
        else:
            assert_unclaimed(stack, wf)
            require(not outputs.get("authorization-request") and claim.get("workflow") != wf["metadata"]["name"],
                    "Denied/no-change attempt acquired authorization or claim.")
        accepted_uid = None
        if policy == "RequireApproval":
            matching_decisions = [item for item in decisions if item["spec"]["workflowUID"] == wf["metadata"]["uid"]]
            require(len(matching_decisions) == 1, "Missing/ambiguous current decision record.")
            assert_accepted_decision(stack, wf, matching_decisions[0], token)
            accepted_uid = matching_decisions[0]["metadata"]["uid"]
        target = lab.get(TARGET, "configmap", STACK)
        after = target_snapshot(target)
        if before is not None and not applied:
            require(after == before, "A non-applying individual request changed target UID/RV/data.")
        if before is not None and applied:
            require(after["uid"] == before["uid"] and after["resourceVersion"] != before["resourceVersion"], "Approved update did not preserve UID/change RV.")
        matching = [item for item in lab.workflows(STACK)
                    if json.loads(next(p["value"] for p in item["spec"]["arguments"]["parameters"] if p["name"] == "intent"))["intent"].get("runRequest", {}).get("uid") == request["metadata"]["uid"]]
        require(len(matching) == 1, "One individual request created duplicate Workflows.")
        checks["cases"][label] = {"case": label, "status": "PASS", "requestUID": current["metadata"]["uid"],
                         "requestPhase": phase, "workflowUID": wf["metadata"]["uid"], "intentHash": envelope["intentHash"],
                         "baseIntentHash": current["status"]["baseIntentHash"], "overridesHash": current["status"]["overridesHash"],
                         "planHash": token, "policyDecision": policy, "applyPodCount": int(applied),
                         "acceptedDecisionUID": accepted_uid,
                         "workflowCount": len(matching), "targetBefore": before, "targetAfter": after}
        save()
        return after

    save()
    checks["activeCase"] = "allow"
    allow = submit("allow")
    first = finish("allow", allow, "Succeeded", "Verified", "AutoApply", applied=True)
    require(lab.cidr(STACK) == BASELINE, "Initial individual effect has wrong data.")
    checks["activeCase"] = "deny"
    denied = submit("deny", DENIED)
    finish("deny", denied, "Blocked", "Blocked", "Deny", before=first)
    checks["activeCase"] = "reject"
    rejected = submit("reject", CHANGE)
    rejected_gate = waiting(rejected, first)
    old_reject = decision(rejected_gate, "Reject")
    finish("reject", rejected, "Blocked", "Blocked", "RequireApproval", before=first)
    checks["activeCase"] = "reject-replay-and-approve"
    approved = submit("approve", CHANGE)
    approved_gate = waiting(approved, first)
    replay(old_reject, approved_gate, first)
    old_approve = decision(approved_gate, "Approve")
    changed = finish("reject-replay-and-approve", approved, "Succeeded", "Verified", "RequireApproval", applied=True, before=first)
    require(lab.cidr(STACK) == CHANGE, "Approved individual update has wrong data.")
    checks["activeCase"] = "approval-replay-and-reject"
    fresh = submit("fresh-review", BASELINE)
    fresh_gate = waiting(fresh, changed)
    replay(old_approve, fresh_gate, changed)
    decision(fresh_gate, "Reject")
    finish("approval-replay-and-reject", fresh, "Blocked", "Blocked", "RequireApproval", before=changed)
    checks["activeCase"] = "nochanges"
    no_changes = submit("nochanges", CHANGE)
    finish("nochanges", no_changes, "Succeeded", "NoChanges", "NoChanges", before=changed)
    for saved in decisions:
        live = lab.get(STACKS, "iacstackapproval", saved["metadata"]["name"])
        require(live["metadata"]["uid"] == saved["metadata"]["uid"] and live["spec"] == saved["spec"], "A previous decision was mutated.")
    require(lab.stack(STACK)["spec"] == base["spec"], "Requests changed the base definition.")
    save()
