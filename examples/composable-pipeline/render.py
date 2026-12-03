#!/usr/bin/env python3
"""Render isolated reference labs; does not deploy or publish anything."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parent
NS = "argo-workflows"
SA = "iacstack-quickstart"
REPOSITORY = "https://github.com/iacstack/iac-stack-controller.git"
MODULE = "website/static/examples/quickstart/module"
REVISION = "c562e6e2cdb1aae8c8a58fe86191f2dfd5f709ef"
OPA = "openpolicyagent/opa:1.11.0-static-debug"
SCANNER = "bridgecrew/checkov:3.3.17"



class Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def dump(value):
    return yaml.dump(value, Dumper=Dumper, sort_keys=False)


def resource(api, kind, name, namespace=NS, **body):
    return {
        "apiVersion": api, "kind": kind,
        "metadata": {"name": name, "namespace": namespace}, **body,
    }


def config(prefix, paths):
    data = {p.name: p.read_text() for p in sorted(paths)}
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
    return resource("v1", "ConfigMap", f"{prefix}-{digest}", immutable=True, data=data)


def mount(name, path, read_only=False):
    return {"name": name, "mountPath": path, "readOnly": read_only}


def parameter(name, value):
    return {"name": name, "value": value}


def output(name, path, global_name=None, default=None):
    p = {"name": name, "valueFrom": {"path": path}}
    if global_name:
        p["globalName"] = global_name
    if default is not None:
        p["valueFrom"]["default"] = default
    return p


def step(name, ref=None, arguments=None, when=None):
    s = {"name": name}
    if ref:
        s["templateRef"] = {"name": ref, "template": name}
    else:
        s["template"] = name
    if arguments:
        s["arguments"] = {"parameters": [parameter(k, v) for k, v in arguments.items()]}
    if when:
        s["when"] = when
    return [s]


def workflow_blocks(opts, policy_keys):
    # OPA recursively follows ConfigMap projection symlinks when passed the
    # directory. Read each projected file exactly once.
    policy_args = [arg for name in sorted(policy_keys) for arg in ("--data", f"/policy/{name}")]
    out = {}
    runtime_env = {
        "INTENT": "{{workflow.parameters.intent}}",
        "WORKFLOW": "{{workflow.name}}",
        "IAC_ENGINE": opts.engine,
        "IACSTACK_BACKEND": opts.backend,
    }
    if opts.backend == "s3":
        runtime_env.update(IACSTACK_S3_BUCKET=opts.s3_bucket, IACSTACK_S3_REGION=opts.s3_region,
                           IACSTACK_S3_PREFIX=opts.s3_prefix)
    auth_env = {"ASSUME_ROLE_FIRST": opts.first_role, "ASSUME_ROLE_SECOND": opts.second_role}

    def make(name, inputs, env, outputs, workspace=False):
        item = {"name": name, "activeDeadlineSeconds": 900}
        if inputs:
            item["inputs"] = {"parameters": [{"name": key} for key in inputs]}
        item["container"] = {
            "image": opts.runner_image, "imagePullPolicy": "IfNotPresent",
            "command": ["bash"], "args": [f"/lab/scripts/{name}.sh"],
            "env": [parameter(k, v) for k, v in (runtime_env | env).items()],
            "volumeMounts": [mount("lab-scripts", "/lab/scripts", True)]
            + ([mount("workspace", "/workspace")] if workspace else []),
        }
        if outputs:
            item["outputs"] = {"parameters": outputs}
        out[name] = item

    binding = output("resolved-source", "/tmp/resolved-source", "resolved-source")
    result = output("execution-result", "/tmp/execution-result", "execution-result", "")
    state = output("execution-state", "/tmp/execution-state", "execution-state")
    make("validate", [], {}, [], True)
    make("plan", ["policy-enabled", "profiles"], auth_env | {
        "REPORT_ENABLED": str(opts.report).lower(),
        "PUBLISH_REVIEW": str(opts.managed_approval).lower(),
        "POLICY_ENABLED": "{{inputs.parameters.policy-enabled}}",
        "POLICY_PROFILES": "{{inputs.parameters.profiles}}",
    }, [binding, output("plan-exit", "/tmp/plan-exit"), output("plan-token", "/tmp/plan-token")], True)
    if opts.report:
        out["plan"]["outputs"].setdefault("artifacts", []).append(
            {"name": "plan-review", "path": "/tmp/plan.html", "archive": {"none": {}}})
    if opts.managed_approval:
        out["plan"]["outputs"].setdefault("artifacts", []).append(
            {"name": "plan-review-text", "path": "/tmp/plan.txt", "archive": {"none": {}}})
        make("approval-request", ["plan-id"], {"PLAN_ID": "{{inputs.parameters.plan-id}}", "APPROVAL_TTL": f"{opts.approval_seconds}s", "REQUIRE_CHG": str(opts.require_change_ticket).lower()},
             [output("approval-envelope", "/tmp/iacstack-approval-request", "approval-request")])
    make("route", ["plan-exit", "security", "policy", "manual"], {
        "PLAN_EXIT": "{{inputs.parameters.plan-exit}}",
        "SECURITY_DECISION": "{{inputs.parameters.security}}",
        "POLICY_DECISION": "{{inputs.parameters.policy}}",
        "MANUAL": "{{inputs.parameters.manual}}",
    }, [output("decision", "/tmp/decision"), state])
    make("authorize", ["decision", "approval", "token", "authorization"], {
        "DECISION": "{{inputs.parameters.decision}}",
        "APPROVAL": "{{inputs.parameters.approval}}",
        "TOKEN": "{{inputs.parameters.token}}",
        "AUTHORIZATION_ENABLED": "{{inputs.parameters.authorization}}",
    }, [output("apply-request", "/tmp/apply-request"),
        output("authorization-request", "/tmp/authorization-request", "authorization-request", ""), result])
    make("apply", ["token", "authorization"], auth_env | {
        "TOKEN": "{{inputs.parameters.token}}",
        "AUTHORIZATION_ENABLED": "{{inputs.parameters.authorization}}",
    }, [result], True)
    out["checkov"] = {
        "name": "checkov", "activeDeadlineSeconds": 180,
        "container": {
            "image": SCANNER, "command": ["python3"], "args": ["/lab/scripts/checkov.py"],
            "env": [parameter("HOME", "/tmp")],
            "volumeMounts": [mount("lab-scripts", "/lab/scripts", True), mount("workspace", "/workspace", True)],
        },
    }
    out["opa"] = {
        "name": "opa", "activeDeadlineSeconds": 60,
        "container": {
            "image": OPA, "command": ["/bin/sh"], "args": ["/lab/scripts/opa.sh", *policy_args],
            "volumeMounts": [mount("lab-scripts", "/lab/scripts", True), mount("policy", "/policy", True),
                             mount("workspace", "/workspace", True)],
        },
    }
    return list(out.values())


def render(opts):
    recipes = yaml.safe_load(opts.recipes.read_text())
    catalog = json.loads((ROOT / "policy/profiles.json").read_text())["iacstack_profiles"]
    if not isinstance(recipes, dict) or not recipes:
        raise ValueError("Expected a nonempty map of recipes")
    scripts_root = ROOT / "scripts"
    script_paths = sorted(p for p in scripts_root.rglob("*")
                          if p.is_file() and p.suffix in (".sh", ".py"))
    if len({p.name for p in script_paths}) != len(script_paths):
        raise ValueError("Script filenames must be unique across the ConfigMap")
    scripts = config("iacstack-compose-scripts", script_paths)
    # ConfigMap keys cannot contain slashes; the volume projection restores folders.
    script_items = [{"key": p.name, "path": p.relative_to(scripts_root).as_posix()} for p in script_paths]
    policy = config("iacstack-compose-policy", [
        *[p for p in (ROOT / "policy").glob("*.rego") if not p.name.endswith("_test.rego")],
        ROOT / "policy/profiles.json",
    ])
    variant = (
        opts.runner_image, opts.engine, opts.report, opts.managed_approval, opts.approval_seconds, opts.require_change_ticket, opts.first_role, opts.second_role,
        scripts["metadata"]["name"], script_items, policy["metadata"]["name"],
        opts.backend, opts.s3_bucket, opts.s3_region, opts.s3_prefix,
    )
    # Different renderer inputs do not overwrite the block library used by an active run.
    blocks_name = "iacstack-compose-blocks-" + hashlib.sha256(repr(variant).encode()).hexdigest()[:14]
    blocks = resource("argoproj.io/v1alpha1", "WorkflowTemplate", blocks_name,
                      spec={"templates": workflow_blocks(opts, policy["data"])})
    workflows, aliases, stacks, claims = [], [], [], []
    for name, recipe in recipes.items():
        if not isinstance(name, str) or not re.fullmatch("[a-z][a-z0-9-]{0,29}", name):
            raise ValueError("Invalid recipe name")
        stages = recipe["steps"]
        allowed = {"validate", "plan", "checkov", "opa", "approval", "apply"}
        if (stages[:2] != ["validate", "plan"] or stages[-1] != "apply"
                or set(stages) - allowed or len(set(stages)) != len(stages)
                or ("approval" in stages and stages[-2] != "approval")):
            raise ValueError(f"Invalid step order in {name}")
        manual = "approval" in stages
        governed = "opa" in stages
        scanned = "checkov" in stages
        profiles = recipe.get("profiles", [])
        if not isinstance(profiles, list) or any(p not in catalog for p in profiles) or bool(profiles) != governed:
            raise ValueError(f"Invalid policy profiles in {name}")
        authorization = manual or governed or scanned
        auth = str(authorization).lower()
        stack = f"compose-{name}"
        pipeline = [
            step("validate", blocks_name),
            step("plan", blocks_name, {"policy-enabled": str(governed).lower(), "profiles": json.dumps(profiles)}),
        ]
        pipeline.extend(step(stage, blocks_name) for stage in stages if stage in ("checkov", "opa"))
        pipeline.append(step("route", blocks_name, {
            "plan-exit": "{{steps.plan.outputs.parameters.plan-exit}}",
            "security": "{{steps.checkov.outputs.result}}" if scanned else "Pass",
            "policy": "{{steps.opa.outputs.result}}" if governed else "AutoApply",
            "manual": str(manual).lower(),
        }))
        approval_value = "Reject"
        local_templates = []
        if manual or governed:
            approval_when = "{{steps.route.outputs.parameters.decision}} == RequireApproval"
            if opts.managed_approval:
                pipeline.append(step("approval-request", blocks_name, {
                    "plan-id": "{{steps.plan.outputs.parameters.plan-token}}",
                }, approval_when))
                pipeline.append(step("approval", arguments={
                    "iacstack-approval-request": "{{steps.approval-request.outputs.parameters.approval-envelope}}",
                }, when=approval_when))
            else:
                pipeline.append(step("approval", when=approval_when))
            approval_value = "{{=steps.route.outputs.parameters.decision == 'RequireApproval' ? steps.approval.outputs.parameters.approval : 'Reject'}}"
            local_templates.append({
                "name": "approval", "suspend": {"duration": "24h"},
                "inputs": {"parameters": [{"name": "approval", "enum": ["Reject", "Approve"],
                                            "default": "Reject", "description": "Review the saved plan before approving."}]},
                "outputs": {"parameters": [{"name": "approval", "valueFrom": {"supplied": {}, "default": "Reject"}}]},
            })
            if opts.managed_approval:
                local_templates[-1]["suspend"]["duration"] = f"{opts.approval_seconds}s"
                local_templates[-1]["inputs"]["parameters"].append(
                    {"name": "iacstack-approval-request"})
                if opts.require_change_ticket:
                    local_templates[-1]["inputs"]["parameters"].append(
                        {"name": "chg", "default": "", "description": "Change ticket"})
                    local_templates[-1]["outputs"]["parameters"].append(
                        {"name": "chg", "valueFrom": {"supplied": {}, "default": ""}})
        pipeline.append(step("authorize", blocks_name, {
            "decision": "{{steps.route.outputs.parameters.decision}}", "approval": approval_value,
            "token": "{{steps.plan.outputs.parameters.plan-token}}", "authorization": auth,
        }))
        pipeline.append(step("apply", blocks_name, {
            "token": "{{steps.authorize.outputs.parameters.apply-request}}", "authorization": auth,
        }, "{{=steps.authorize.outputs.parameters['apply-request'] != 'none'}}"))
        wf = {
            "entrypoint": "pipeline", "serviceAccountName": SA,
            "securityContext": {"runAsUser": 10001, "runAsGroup": 10001, "runAsNonRoot": True, "fsGroup": 10001},
            "arguments": {"parameters": [{"name": "intent"}]},
            "volumeClaimGC": {"strategy": "OnWorkflowCompletion"},
            "volumeClaimTemplates": [{"metadata": {"name": "workspace"}, "spec": {
                "accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": "1Gi"}},
            }}],
            "volumes": [{"name": "lab-scripts", "configMap": {"name": scripts["metadata"]["name"], "items": script_items}},
                        {"name": "policy", "configMap": {"name": policy["metadata"]["name"]}}],
            "templates": [{"name": "pipeline", "steps": pipeline}, *local_templates],
        }
        workflows.append(resource("argoproj.io/v1alpha1", "WorkflowTemplate", f"iacstack-{stack}", spec=wf))
        params = {"resolvedSource": "resolved-source", "state": "execution-state", "result": "execution-result"}
        if authorization:
            claims.append(stack)
            params["authorization"] = "authorization-request"
        if opts.managed_approval and (manual or governed):
            params["approvalRequest"] = "approval-request"
        aliases.append({
            "name": stack, "namespace": NS, "templateRef": {"name": f"iacstack-{stack}"},
            "serviceAccountName": SA, "contract": {"authorization": authorization},
            "parameters": {"input": {"intent": "intent"}, "output": params},
        })
        stacks.append(resource("iacstack.io/v1alpha1", "IaCStack", stack, "platform-system", spec={
            "sourceRef": {"repository": REPOSITORY, "path": MODULE, "version": opts.source_revision},
            "workflowRef": {"name": stack}, "inputs": {"message": f"Hello from {stack}"},
            "lifecycle": {"deletionPolicy": "Retain"},
        }))
    roles = []
    if claims:
        roles = [
            resource("rbac.authorization.k8s.io/v1", "Role", "iacstack-compose-claim", "platform-system", rules=[
                {"apiGroups": ["iacstack.io"], "resources": ["iacstacks"], "resourceNames": claims, "verbs": ["get"]},
                {"apiGroups": ["iacstack.io"], "resources": ["iacstacks/status"], "resourceNames": claims, "verbs": ["patch"]},
            ]),
            resource("rbac.authorization.k8s.io/v1", "RoleBinding", "iacstack-compose-claim", "platform-system",
                     subjects=[{"kind": "ServiceAccount", "name": SA, "namespace": NS}],
                     roleRef={"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": "iacstack-compose-claim"}),
        ]
    opts.out.mkdir(parents=True, exist_ok=True)
    (opts.out / "workflows.yaml").write_text("---\n".join(dump(x) for x in [scripts, policy, *roles, blocks, *workflows]))
    values = {"controller": {"stackNamespace": "platform-system"}, "defaultWorkflow": aliases[0]["name"], "workflows": aliases}
    (opts.out / "controller-values.yaml").write_text(dump(values))
    for stack in stacks:
        (opts.out / f"{stack['metadata']['name']}.yaml").write_text(dump(stack))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--recipes", type=Path, default=ROOT / "recipes.yaml")
    p.add_argument("--runner-image", default="iacstack-runner-opentofu:compose-dev")
    p.add_argument("--engine", choices=("terraform", "tofu"), default="tofu")
    p.add_argument("--source-revision", default=REVISION)
    p.add_argument("--report", action="store_true",
                   help="Publish plan.html (requires the development CLI and an Argo artifact repository)")
    p.add_argument("--managed-approval", action="store_true",
                   help="Publish plan.txt and enable Kubernetes approval for manual and OPA gates (requires artifact storage)")
    p.add_argument("--approval-seconds", type=int, default=86400)
    p.add_argument("--require-change-ticket", action="store_true")
    p.add_argument("--backend", choices=("kubernetes", "s3"), default="kubernetes")
    p.add_argument("--s3-bucket", default="")
    p.add_argument("--s3-region", default="")
    p.add_argument("--s3-prefix", default="")
    p.add_argument("--first-role", default="")
    p.add_argument("--second-role", default="")
    args = p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.source_revision):
        p.error("source revision must be a full commit SHA")
    if args.backend == "s3":
        segment = r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}"
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", args.s3_bucket)
                or len(args.s3_region) > 32 or not re.fullmatch(r"[a-z]{2}(-[a-z0-9]+)+-[0-9]+", args.s3_region)
                or len(args.s3_prefix) > 180 or not re.fullmatch(rf"{segment}(/{segment})*", args.s3_prefix)):
            p.error("S3 requires a DNS-safe --s3-bucket (no periods), --s3-region, and --s3-prefix")
    elif any((args.s3_bucket, args.s3_region, args.s3_prefix)):
        p.error("S3 fields require --backend s3")
    arn = r"arn:aws(-[a-z]+)*:iam::[0-9]{12}:role/[a-zA-Z0-9+=,.@_/-]+"
    if (args.second_role and not args.first_role
            or any(v and not re.fullmatch(arn, v) for v in [args.first_role, args.second_role])):
        p.error("provide zero, one, or two valid IAM roles in order")
    try:
        render(args)
    except (KeyError, TypeError, ValueError) as error:
        p.error(str(error))


if __name__ == "__main__":
    main()
