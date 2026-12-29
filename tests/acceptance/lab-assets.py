#!/usr/bin/env python3
"""Check published lab bundles without AWS, Docker, or a Kubernetes cluster."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import yaml

ROOT = Path(__file__).resolve().parents[2] / "website/static/examples"

BASH = shutil.which("bash")

def command(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout

def bundle(name):
    return list(yaml.safe_load_all(command("kubectl", "kustomize", ROOT / name)))

def check_workflows(docs):
    cmaps = {d["metadata"]["name"]: d for d in docs if d["kind"] == "ConfigMap"}
    workflows = {d["metadata"]["name"]: d["spec"] for d in docs if d["kind"] == "WorkflowTemplate"}

    for name, workflow in workflows.items():
        for recipe in workflow["templates"]:
            for step in (s for group in recipe.get("steps", []) for s in group):
                if ref := step.get("templateRef"):
                    assert ref["template"] in {t["name"] for t in workflows[ref["name"]]["templates"]}, (name, ref)
            for volume in workflow.get("volumes", []) + recipe.get("volumes", []):
                if cm := volume.get("configMap"):
                    assert cm["name"] in cmaps, (name, cm)
                    assert cmaps[cm["name"]]["immutable"] is True, cm
            if container := recipe.get("container"):
                assert all(isinstance(e["name"], str) and isinstance(e.get("value", ""), str)
                           for e in container.get("env", [])), (name, recipe["name"])
                if recipe["name"] == "apply" and name != "iacstack-quickstart-direct":
                    env = {e["name"]: e.get("value") for e in container["env"]}
                    assert env.get("IACSTACK_WORKFLOW_UID") == "{{workflow.uid}}", name
                if container["command"] == ["bash", "-c"]:
                    command(BASH, "-n", input=container["args"][0])
                script_args = [a for a in container.get("args", []) if a.startswith("/lab/scripts/")]
                if script_args:
                    volume = next(v for v in recipe["volumes"] if v["name"] == "lab-scripts")
                    mount = next(m for m in container["volumeMounts"] if m["name"] == volume["name"])
                    assert mount == {"name": "lab-scripts", "mountPath": "/lab/scripts", "readOnly": True}
                    shell = shutil.which(container["command"][0])
                    for script in script_args:
                        command(shell, "-n", input=cmaps[volume["configMap"]["name"]]["data"][Path(script).name])
    return workflows

def check_aliases(values, workflows, stacks):
    config = yaml.safe_load(values.read_text())
    aliases = {alias["name"]: alias for alias in config["workflows"]}
    assert len(aliases) == len(config["workflows"]), values

    def connected_outputs(template, seen):
        if template in seen:
            return set()
        seen.add(template)
        outputs = set()
        for recipe in workflows[template]["templates"]:
            outputs.update(p["globalName"] for p in recipe.get("outputs", {}).get("parameters", [])
                           if p.get("globalName"))
            for step in (s for group in recipe.get("steps", []) for s in group):
                if ref := step.get("templateRef"):
                    outputs.update(connected_outputs(ref["name"], seen))
        return outputs

    for path, expected_alias in stacks:
        stack = yaml.safe_load(path.read_text())
        selected = stack["spec"]["workflowRef"]["name"]
        assert selected == expected_alias, path
        alias = aliases[selected]
        if alias["contract"]["authorization"]:
            assert alias["contract"]["controllerClaim"] is True, selected
        name = alias["templateRef"]["name"]
        workflow = workflows[name]
        assert alias["serviceAccountName"] == workflow["serviceAccountName"], name
        mapped = alias["parameters"]
        assert mapped["input"]["intent"] in {
            p["name"] for p in workflow["arguments"]["parameters"]
        }, name
        assert set(mapped["output"].values()) <= connected_outputs(name, set()), name


def check_manual_decisions(workflow):
    # Exercise the published shell branch offline. The stub records CLI calls only.
    authorize = next(t for t in workflow["templates"] if t["name"] == "authorize")
    entry, = authorize["container"]["args"]
    assert entry in {"/opt/kit/scripts/profiles/kind-lab/pvc/authorize.sh",
                     "/opt/kit/scripts/profiles/eks-lab/s3/authorize.sh"}
    script = (ROOT.parents[2] / entry.removeprefix("/opt/kit/")).read_text()
    code = 'iacstack() { echo "$*"; }\n' + script.replace("/tmp/", "./")
    with TemporaryDirectory() as work:
        for decision in ("Approve", "Reject", "", "unexpected"):
            env = dict(os.environ, APPROVAL=decision, TOKEN="example-plan")
            result = command(BASH, "-c", code, cwd=work, env=env)
            expected = ("authorization request --token example-plan" if decision == "Approve"
                        else "result --outcome Blocked --reason ApprovalRejected")
            assert result.splitlines() == [expected], decision


def check_reports():
    script = ROOT / "eks-lab/reports/render-report.sh"
    metadata = dict(stack="<lab>&", environment="SANDBOX", engine="Terraform", version="1.0",
                    operation="apply", execution="attempt", revision="git", workflow="workflow",
                    generated="now", fingerprint="example-sha", policy_revision="policy-sha")
    args = [part for key, value in metadata.items() for part in ("--arg", key, value)]
    def render(mode, payload):
        report = command(BASH, script, "--arg", "mode", mode, *args, input=json.dumps(payload))
        assert "&lt;lab&gt;&amp;" in report and "example-sha" in report
        return report

    plan = {"format_version": "1.2", "terraform_version": "1.0", "planned_values": {},
            "configuration": {}, "resource_changes": []}
    assert "No infrastructure changes detected" in render("plan", plan)
    plan["resource_changes"] = [{
        "address": "<target>", "change": {
            "actions": ["create"], "before": None,
            "after": {"name": "<visible>", "message": "must-not-render", "token": "must-not-render"},
            "after_sensitive": {"message": True}, "after_unknown": {"id": True},
        }
    }]
    report = render("plan", plan)
    assert "<strong>1</strong> create" in report
    assert all(element in report for element in ("&lt;target&gt;", "&lt;visible&gt;", "Known after apply", "[REDACTED]"))
    assert "must-not-render" not in report
    for decision in ("Deny", "AutoApply", "RequireApproval", "NoChanges"):
        assert f"({decision})" in render("policy", decision)
    for mode, payload in (("plan", {}), ("policy", "unexpected")):
        rc = subprocess.run([BASH, script, "--arg", "mode", mode, *args],
                            input=json.dumps(payload), text=True, capture_output=True).returncode
        assert rc != 0, mode

def check_eks_prepare():
    with TemporaryDirectory() as temp:
        work = Path(temp)
        lab = work / "eks-lab"
        shutil.copytree(ROOT / "eks-lab", lab, ignore=shutil.ignore_patterns("rendered"))
        rendered = lab / "rendered"
        bin_dir = work / "bin"
        bin_dir.mkdir()
        stub_kubectl = bin_dir / "kubectl"
        stub_kubectl.write_bytes(b"""#!/bin/bash
set -eu
case "$*" in
  'config current-context')
    printf 'example-context\n' ;;
  "config view --minify -o jsonpath={.clusters[0].name}")
    printf '%s' "$SELECTED_ARN" ;;
  "config view --minify -o jsonpath={.clusters[0].cluster.server}")
    printf '%s' "$SELECTED_ENDPOINT" ;;
  *) exit 99 ;;
esac
""")
        stub_aws = bin_dir / "aws"
        stub_aws.write_bytes(b"""#!/bin/bash
set -eu
[[ "$1" == --region && "$2" == "$EXPECTED_REGION" ]]
shift 2
case "$1 $2" in
  'sts get-caller-identity')
    printf '%s\n' "$AWS_SESSION_ACCOUNT" ;;
  'eks describe-cluster')
    [[ "$3" == --name && "$4" == example ]]
    printf '%s\t%s\t%s\n' "$CLUSTER_ARN" "$CLUSTER_VPC" "$CLUSTER_ENDPOINT" ;;
  'ec2 describe-security-groups')
    printf 'runner AWS CLI forwarded expected location\n' ;;
  *) exit 99 ;;
esac
""")
        for stub in (stub_kubectl, stub_aws):
            stub.chmod(0o755)
        account, region, vpc = "123456789012", "eu-west-1", "vpc-0123456789abcdef0"
        arn, endpoint = f"arn:aws:eks:{region}:{account}:cluster/example", "https://example.eks.amazonaws.com"
        env = {
            **os.environ, "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "SELECTED_ARN": arn, "SELECTED_ENDPOINT": endpoint + "/",
            "AWS_SESSION_ACCOUNT": account, "CLUSTER_ARN": arn,
            "CLUSTER_VPC": vpc, "CLUSTER_ENDPOINT": endpoint, "EXPECTED_REGION": region,
        }
        prepare = [BASH, lab / "prepare.sh", "example", "iacstack-docs-test"]
        for changes in (
            {"SELECTED_ARN": arn.replace("/example", "/other")},
            {"AWS_SESSION_ACCOUNT": "987654321098"},
            {"CLUSTER_ARN": arn.replace("/example", "/other")},
            {"SELECTED_ENDPOINT": "https://other.eks.amazonaws.com"},
        ):
            result = subprocess.run(prepare, env={**env, **changes}, text=True, capture_output=True)
            assert result.returncode == 2 and not rendered.exists(), (changes, result.stderr)
        assert "Context: example-context" in command(*prepare, env=env)
        for field, value in (("aws-account", account), ("vpc-id", vpc), ("aws-region", region)):
            assert (rendered / field).read_text().strip() == value
        assert "runner AWS CLI forwarded expected location" in command(
            BASH, lab / "lab-aws.sh", "ec2", "describe-security-groups", env=env
        )

def main():
    direct = check_workflows(bundle("quickstart"))
    local = check_workflows(list(yaml.safe_load_all((ROOT / "kind-lab/quickstart-manual.yaml").read_text())))
    check_manual_decisions(local["iacstack-kind-review"])
    kind = check_workflows(bundle("consumer") + [yaml.safe_load((ROOT / "kind-lab/manual-workflow.yaml").read_text())])
    check_aliases(ROOT / "kind-lab/controller-values.yaml", direct | kind, (
        (ROOT / "quickstart/stack.yaml", "direct"),
        (ROOT / "kind-lab/manual.yaml", "manual-lab"),
        (ROOT / "consumer/auto.yaml", "governed-lab"),
        (ROOT / "consumer/deny.yaml", "governed-lab"),
    ))
    with TemporaryDirectory() as temp:
        lab = Path(temp) / "eks-lab"
        shutil.copytree(ROOT / "eks-lab", lab, ignore=shutil.ignore_patterns("rendered"))
        rendered = lab / "rendered"
        renderer = lab / "render.sh"
        account, vpc, bucket = "123456789012", "vpc-0123456789abcdef0", "iacstack-docs-test"
        for region in ("cn-north-1", "us-gov-west-1", "invalid/region"):
            result = subprocess.run([BASH, renderer, region, account, vpc, bucket],
                                    text=True, capture_output=True)
            assert result.returncode == 2 and not rendered.exists(), (region, result.stderr)
        for region, suffix in (("us-east-1", "use1"), ("eu-west-1", "eu-west-1")):
            command(BASH, renderer, region, account, vpc, bucket)
            assert (rendered / "s3-suffix").read_text().strip() == suffix
            docs = bundle(rendered)
            eks = check_workflows(docs)
            check_aliases(rendered / "controller-values.yaml", direct | eks, (
                (rendered / "direct-stack.yaml", "direct-aws-sg"),
                (rendered / "manual-stack.yaml", "manual-aws-sg"),
                *((rendered / f"{name}.yaml", "governed-opa-aws")
                  for name in ("opa-s3-private", "opa-s3-public", "opa-vpc")),
            ))
            artifact_config = next(d for d in docs if d["metadata"]["name"] == "iacstack-lab-artifacts")
            s3 = yaml.safe_load(artifact_config["data"]["s3"])["s3"]
            assert s3["endpoint"] == f"s3.{region}.amazonaws.com"
            assert s3["region"] == region and s3["bucket"] == bucket
            for template_name, steps_to_check in (
                ("iacstack-direct-aws-sg-steps", {"validate", "plan", "apply"}),
                ("iacstack-manual-aws-sg", {"validate", "plan", "apply"}),
                ("iacstack-governed-opa-aws-steps", {"plan", "apply", "observe"}),
            ):
                recipes = {t["name"]: t for t in eks[template_name]["templates"]}
                for step in steps_to_check:
                    env = {e["name"]: e["value"] for e in recipes[step]["container"]["env"]}
                    assert env["LAB_AWS_REGION"] == region
                    if step != "observe":
                        assert env["LAB_EXPECTED_ACCOUNT"] == account
                        assert env["LAB_BUCKET"] == bucket
                        if template_name == "iacstack-governed-opa-aws-steps":
                            assert env["LAB_S3_SUFFIX"] == suffix
                        else:
                            assert env["LAB_EXPECTED_VPC"] == vpc
            opa_permissions = (rendered / "opa-permissions.json").read_text()
            sg_permissions = (rendered / "sg-permissions.json").read_text()
            assert f"arn:aws:ec2:{region}:{account}:vpc/{vpc}" in sg_permissions
            assert f"arn:aws:ec2:{region}:{account}:vpc/*" in opa_permissions
            for visibility in ("public", "private"):
                assert f"arn:aws:s3:::iacstack-opa-s3-{visibility}-{account}-{suffix}" in opa_permissions
            for path in (*rendered.rglob("*.yaml"), *rendered.glob("*-permissions.json")):
                assert all(marker not in path.read_text() for marker in (
                    "LAB_ACCOUNT_ID", "LAB_STATE_BUCKET", "LAB_VPC_ID", "LAB_REGION", "LAB_BUCKET_SUFFIX"
                )), path
    def steps(workflow):
        return [s["name"] for group in workflow["templates"][0]["steps"] for s in group]
    assert "policy" not in steps(kind["iacstack-kind-manual"])
    assert steps(eks["iacstack-direct-aws-sg"]) == ["validate", "plan", "apply"]
    direct = eks["iacstack-direct-aws-sg"]
    direct_steps = eks["iacstack-direct-aws-sg-steps"]["templates"]
    assert [t["name"] for t in direct_steps] == ["validate", "plan", "apply"]
    assert all(not v["name"].startswith(("report", "policy")) for v in direct["volumes"])
    plan = next(t for t in direct_steps if t["name"] == "plan")
    assert {a["name"] for a in plan["outputs"]["artifacts"]} == {"workspace"}
    assert all(m["mountPath"] != "/review" for m in plan["container"]["volumeMounts"])
    plan_script = (ROOT / "eks-lab/scripts/security-group/plan.sh").read_text()
    assert "render-report" not in plan_script and "plan-review" not in plan_script
    for workflow, expected in (
        ("iacstack-manual-aws-sg", {"plan-review-text"}),
        ("iacstack-governed-opa-aws-steps", {"plan-review", "policy-review"}),
    ):
        artifacts = {a["name"] for t in eks[workflow]["templates"]
                     for a in t.get("outputs", {}).get("artifacts", [])}
        assert expected <= artifacts, workflow
    manual = eks["iacstack-manual-aws-sg"]
    check_manual_decisions(manual)
    assert steps(manual) == ["validate", "plan", "change"]
    change = next(t for t in manual["templates"] if t["name"] == "change")
    assert [s["name"] for group in change["steps"] for s in group] == [
        "review", "manual-approval", "authorize", "apply"
    ]
    assert "policy" in steps(eks["iacstack-governed-opa-aws"])
    check_reports()
    check_eks_prepare()
    print("Lab ConfigMaps, templates, scripts and optional HTML reports verified.")

if __name__ == "__main__":
    main()
