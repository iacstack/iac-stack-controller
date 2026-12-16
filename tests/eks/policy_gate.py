"""Test-only adapter: use the real Policy Gate in the managed EKS workflow."""
from pathlib import Path

FIXTURE = Path("tests/eks/policy-gate")
CONFIGMAP = "eks-policy-gate-fixture"
VARIANTS = {
    "pg-uat": ("opa", "uat"),
    "pg-production": ("opa", "production"),
    "pg-invalid": ("opa", "uat"),
    "pg-combined": ("combined", "uat"),
}
# The shared reference workflow accepts only names in the compose-* lab scope.
STACK_NAMES = (
    "compose-pg-allow", "compose-pg-review", "compose-pg-reject",
    "compose-pg-deny", "compose-pg-error", "compose-pg-combined",
)
PINNED_FILES = ("pack.yaml", "advisory.yaml", "configmap.rego", "deploy.rego", "evaluate.sh")


def configure(template, environment, image, *, invalid=False):
    templates = {item["name"]: item for item in template["spec"]["templates"]}
    plan = templates["plan"]["container"]
    next(item for item in plan["env"] if item["name"] == "POLICY_ENABLED")["value"] = "false"
    plan["env"].extend((
        {"name": "EKS_POLICY_GATE_ENVIRONMENT", "value": environment},
        {"name": "EKS_POLICY_GATE_INVALID_CONTEXT", "value": str(invalid).lower()},
    ))
    spec = template["spec"]
    spec["volumes"].append({"name": "policy-gate", "configMap": {"name": CONFIGMAP}})
    gate = templates["opa"]
    gate.setdefault("annotations", {})["workflows.argoproj.io/display-name"] = "IaC-Policy-Gate"
    gate["container"].update(
        image=image,
        command=["/bin/bash"],
        args=["/lab/policy-gate/evaluate.sh"],
        volumeMounts=[
            {"name": "policy-gate", "mountPath": "/lab/policy-gate", "readOnly": True},
            {"name": "workspace", "mountPath": "/workspace", "readOnly": True},
        ],
    )


def add_plan_export(script):
    marker = '# Pass only managed changes to OPA'
    if script.count(marker) != 1:
        raise ValueError("Policy Gate plan hook no longer matches the fixture")
    return script.replace(marker, '''# Only the test-only Policy Gate template requests the full plan and context.
if [[ -n "${EKS_POLICY_GATE_ENVIRONMENT:-}" ]]; then
  "$IAC_ENGINE" show -json "$plan" > /workspace/deployment-plan.json
  deploy_operation="$operation"
  if [[ "${EKS_POLICY_GATE_INVALID_CONTEXT:-false}" == true ]]; then
    deploy_operation=invalid-fixture-operation
  fi
  jq -cn --arg environment "$EKS_POLICY_GATE_ENVIRONMENT" --arg operation "$deploy_operation" \
    '{environment:$environment,operation:$operation}' > /workspace/deployment-context.json
fi
''' + marker)
