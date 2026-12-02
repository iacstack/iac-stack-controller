#!/usr/bin/env python3
"""Check published lab bundles without AWS, Docker, or a Kubernetes cluster."""
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import yaml

ROOT = Path(__file__).resolve().parents[2] / "website/static/examples"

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
                script_args = [a for a in container.get("args", []) if a.startswith("/lab/scripts/")]
                if script_args:
                    volume = next(v for v in recipe["volumes"] if v["name"] == "lab-scripts")
                    mount = next(m for m in container["volumeMounts"] if m["name"] == volume["name"])
                    assert mount == {"name": "lab-scripts", "mountPath": "/lab/scripts", "readOnly": True}
                    shell = container["command"][0]
                    for script in script_args:
                        command(shell, "-n", input=cmaps[volume["configMap"]["name"]]["data"][Path(script).name])
    return workflows

def check_reports():
    script = ROOT / "eks-lab/reports/render-report.sh"
    metadata = dict(stack="<lab>&", environment="SANDBOX", engine="Terraform", version="1.0",
                    operation="apply", execution="attempt", revision="git", workflow="workflow",
                    generated="now", fingerprint="example-sha", policy_revision="policy-sha")
    args = [part for key, value in metadata.items() for part in ("--arg", key, value)]
    def render(mode, payload):
        report = command("bash", script, "--arg", "mode", mode, *args, input=json.dumps(payload))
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
        rc = subprocess.run(["bash", script, "--arg", "mode", mode, *args],
                            input=json.dumps(payload), text=True, capture_output=True).returncode
        assert rc != 0, mode

def main():
    check_workflows(bundle("quickstart"))
    kind = check_workflows(bundle("consumer") + [yaml.safe_load((ROOT / "kind-lab/manual-workflow.yaml").read_text())])
    with TemporaryDirectory() as temp:
        rendered = Path(temp) / "rendered"
        shutil.copytree(ROOT / "eks-lab", rendered)
        settings = {"LAB_ACCOUNT_ID": "123456789012", "LAB_STATE_BUCKET": "iacstack-docs-test",
                    "LAB_VPC_ID": "vpc-0123456789abcdef0"}
        for path in (*rendered.rglob("*.yaml"), *rendered.glob("*-permissions.json")):
            text = path.read_text()
            for key, value in settings.items():
                text = text.replace(key, value)
            path.write_text(text)
        eks = check_workflows(bundle(rendered))
        env = next(t for t in eks["iacstack-direct-aws-sg-steps"]["templates"]
                   if t["name"] == "plan")["container"]["env"]
        assert {"name": "LAB_EXPECTED_ACCOUNT", "value": settings["LAB_ACCOUNT_ID"]} in env
        assert {"name": "LAB_BUCKET", "value": settings["LAB_STATE_BUCKET"]} in env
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
        ("iacstack-manual-aws-sg-steps", {"plan-review"}),
        ("iacstack-governed-opa-aws-steps", {"plan-review", "policy-review"}),
    ):
        artifacts = {a["name"] for t in eks[workflow]["templates"]
                     for a in t.get("outputs", {}).get("artifacts", [])}
        assert expected <= artifacts, workflow
    assert "manual-approval" in steps(eks["iacstack-manual-aws-sg"])
    assert "policy" not in steps(eks["iacstack-manual-aws-sg"])
    assert "policy" in steps(eks["iacstack-governed-opa-aws"])
    check_reports()
    print("Lab ConfigMaps, templates, scripts and optional HTML reports verified.")

if __name__ == "__main__":
    main()
