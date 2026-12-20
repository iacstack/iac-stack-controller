"""Compare effective controller install permissions, not Helm resource names."""

from pathlib import Path
import os
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
RBAC_KINDS = {"Role", "RoleBinding", "ClusterRole", "ClusterRoleBinding"}


def documents(*args):
    result = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, check=True)
    return [d for d in yaml.safe_load_all(result.stdout) if d]


def crd_specs(resources):
    crds = {d["metadata"]["name"]: d["spec"] for d in resources
            if d["kind"] == "CustomResourceDefinition"}
    if not {"iacstacks.iacstack.io", "iacstackapprovals.iacstack.io",
            "iacstackreconcilerequests.iacstack.io"}.issubset(crds):
        raise AssertionError(f"Missing controller CRDs in {sorted(crds)}")
    return crds


def bound_rules(resources):
    roles = {(d["kind"], d["metadata"].get("namespace", ""), d["metadata"]["name"]): d
             for d in resources if d["kind"] in {"Role", "ClusterRole"}}
    grants = {}
    for d in resources:
        if d["kind"] not in {"RoleBinding", "ClusterRoleBinding"}:
            continue
        scope = d["metadata"].get("namespace", "")
        ref = d["roleRef"]
        role = roles[(ref["kind"], scope if ref["kind"] == "Role" else "", ref["name"])]
        if role.get("aggregationRule"):
            raise AssertionError("Unexpected aggregated controller role")
        for subject in d["subjects"]:
            identity = (d["kind"], scope, subject["kind"], subject.get("apiGroup", ""),
                        subject.get("namespace", ""), subject["name"])
            grants.setdefault(identity, set()).update(
                tuple(sorted((key, tuple(sorted(values))) for key, values in rule.items()))
                for rule in role["rules"])
    if not grants:
        raise AssertionError("No controller grants found")
    return grants


class InstallParityTest(unittest.TestCase):
    def test_crds_and_bound_rbac_match(self):
        helm = documents("helm", "template", "iacstack-controller",
                         "charts/iacstack-controller", "--namespace", "platform-system", "--include-crds")
        kustomize = documents("kubectl", "kustomize", "config")

        self.assertEqual(crd_specs(helm), crd_specs(kustomize))
        self.assertEqual(bound_rules(helm), bound_rules(kustomize))
        self.assertEqual({d["kind"] for d in helm if d["kind"] in RBAC_KINDS}, {"Role", "RoleBinding"})
        self.assertEqual({d["kind"] for d in kustomize if d["kind"] in RBAC_KINDS}, {"Role", "RoleBinding"})

    def test_aws_simple_is_opt_in_and_uses_existing_identity(self):
        base = ["helm", "template", "iacstack-controller", "charts/iacstack-controller",
                "--namespace", "platform-system"]
        disabled = documents(*base)
        self.assertFalse(any(d["kind"] == "WorkflowTemplate" for d in disabled))
        resources = documents(*base, "--set", "awsSimple.enabled=true",
                              "--set", "awsSimple.namespace=sandbox",
                              "--set", "awsSimple.serviceAccountName=existing-runner",
                              "--set", "awsSimple.state.bucket=example-backend-bucket",
                              "--set", "awsSimple.state.region=us-east-1",
                              "--set", "awsSimple.state.prefix=test-cluster")
        templates = [d for d in resources if d["kind"] == "WorkflowTemplate"]
        self.assertEqual(len(templates), 1)
        workflow = templates[0]
        self.assertEqual(workflow["metadata"]["namespace"], "sandbox")
        self.assertEqual(workflow["spec"]["serviceAccountName"], "existing-runner")
        templates = {t["name"]: t for t in workflow["spec"]["templates"]}
        self.assertEqual(workflow["spec"]["entrypoint"], "pipeline")
        self.assertEqual([step[0]["name"] for step in templates["pipeline"]["steps"]], ["approval", "terraform"])
        self.assertIn("suspend", templates["approval"])
        self.assertEqual(templates["approval"]["outputs"]["parameters"][0]["valueFrom"]["default"],
                         "Reject")
        self.assertFalse(any(d["kind"] in {"IaCStack", "Secret"} for d in resources))
        self.assertFalse(any(d["kind"] == "ServiceAccount" and
                             d["metadata"]["name"] == "existing-runner" for d in resources))
        config = next(yaml.safe_load(d["data"]["controller-config.yaml"])
                      for d in resources if d["kind"] == "ConfigMap" and "controller-config.yaml" in d["data"])
        self.assertEqual(config["defaultWorkflow"], "iacstack")
        alias = next(w for w in config["workflows"] if w["name"] == "aws-simple")
        self.assertEqual(alias["namespace"], "sandbox")
        self.assertEqual(alias["templateRef"]["name"], workflow["metadata"]["name"])
        self.assertEqual(alias["serviceAccountName"], "existing-runner")
        script = next(d["data"]["run.sh"] for d in resources
                      if d["kind"] == "ConfigMap" and "run.sh" in d["data"])
        subprocess.run(["bash", "-n"], input=script, text=True, check=True)
        with tempfile.TemporaryDirectory() as directory:
            stub = Path(directory) / "iacstack"
            stub.write_text('#!/bin/bash\n[[ "$*" == "result --outcome Blocked" ]] || exit 43\n')
            stub.chmod(0o700)
            env = {"PATH": directory + os.pathsep + os.defpath}
            for decision in ("Reject", "Typo"):
                subprocess.run(["bash"], input=script, text=True, check=True,
                               env=env | {"AWS_SIMPLE_APPROVAL": decision})
        subprocess.run(["bash", "-n", str(ROOT / "website/static/examples/aws-simple/connect-eks-identity.sh")],
                       check=True)


if __name__ == "__main__":
    unittest.main()
