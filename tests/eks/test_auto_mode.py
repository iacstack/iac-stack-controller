"""Offline checks for the Auto Mode quickstart. No AWS or Kubernetes clients."""
import os
from pathlib import Path
import unittest

import yaml

from candidate import resolve
from v050.preflight import source_preflight


def check_platform(case, cluster, classes, association, runner, role):
    """Check sanitized configuration only. Effective pod principals need live evidence."""
    case.assertIs(cluster["computeConfig"]["enabled"], True)
    case.assertIs(cluster["storageConfig"]["blockStorage"]["enabled"], True)
    defaults = [sc for sc in classes if sc["metadata"].get("annotations", {}).get(
        "storageclass.kubernetes.io/is-default-class") == "true"]
    case.assertEqual(len(defaults), 1)
    sc = defaults[0]
    case.assertEqual(sc["provisioner"], "ebs.csi.eks.amazonaws.com")
    case.assertEqual(sc["parameters"]["encrypted"], "true")
    case.assertEqual(sc["volumeBindingMode"], "WaitForFirstConsumer")
    case.assertIn(sc["reclaimPolicy"], ("Retain", "Delete"))
    case.assertEqual(association["clusterName"], cluster["name"])
    case.assertEqual(association["namespace"], runner["namespace"])
    case.assertEqual(association["serviceAccount"], runner["name"])
    case.assertEqual(association["roleArn"], role)
    case.assertIs(association["disableSessionTags"], False)


class AutoMode(unittest.TestCase):
    def test_platform_fixtures(self):
        cluster = {"name": "lab", "computeConfig": {"enabled": True},
                   "storageConfig": {"blockStorage": {"enabled": True}}}
        sc = {"metadata": {"annotations": {"storageclass.kubernetes.io/is-default-class": "true"}},
              "provisioner": "ebs.csi.eks.amazonaws.com", "parameters": {"encrypted": "true"},
              "volumeBindingMode": "WaitForFirstConsumer", "reclaimPolicy": "Delete"}
        runner = {"namespace": "argo-workflows", "name": "iacstack-aws-sg"}
        link = {"clusterName": "lab", "namespace": "argo-workflows", "serviceAccount": "iacstack-aws-sg",
                "roleArn": "fixture-pvc", "disableSessionTags": False}
        check_platform(self, cluster, [sc], link, runner, "fixture-pvc")
        for name, observed, classes, association in (
            ("managed nodes", dict(cluster, computeConfig={"enabled": False}), [sc], link),
            ("two defaults", cluster, [sc, sc], link),
            ("unencrypted", cluster, [dict(sc, parameters={"encrypted": "false"})], link),
            ("other runner", cluster, [sc], dict(link, serviceAccount="other")),
            ("shared role", cluster, [sc], dict(link, roleArn="fixture-s3")),
        ):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                check_platform(self, observed, classes, association, runner, "fixture-pvc")

    @unittest.skipUnless(os.getenv("EKS_CANDIDATE_DIR"), "requires separate frozen checkout")
    def test_frozen_quickstart(self):
        candidate = Path(os.environ["EKS_CANDIDATE_DIR"])
        workflow = Path(__file__).resolve().parents[2] / ".github/workflows/eks-homologation.yml"
        env = yaml.safe_load(workflow.read_text())["jobs"]["session"]["env"]
        pin = resolve()
        source_preflight(candidate, pin["commit"], pin["tree"],
                         env["EKS_QUALIFICATION_PROFILE"])
        lab = candidate / "website/static/examples/eks-lab"
        runner = next(yaml.safe_load_all((lab / "quickstart-runner.yaml").read_text()))
        values = yaml.safe_load((lab / "quickstart-native.yaml").read_text())
        self.assertEqual(values["workflows"], [])
        native, = values["nativeWorkflows"]
        self.assertEqual(native.get("engine", "argo"), "argo")
        resource = yaml.safe_load((lab / "quickstart-pvc-stack.yaml").read_text())
        stack = resource["spec"]
        self.assertEqual(resource["metadata"]["namespace"], "platform-system")
        self.assertEqual(values["controller"]["stackNamespace"], resource["metadata"]["namespace"])
        self.assertEqual(native["stackNamespace"], resource["metadata"]["namespace"])
        raw = (lab / "quickstart-pvc.yaml").read_text()
        pvc, template = yaml.safe_load_all(raw)
        spec = template["spec"]
        self.assertEqual(runner["kind"], "ServiceAccount")
        self.assertEqual(runner["metadata"]["name"], "iacstack-aws-sg")
        self.assertEqual(runner["metadata"]["namespace"], "argo-workflows")
        self.assertEqual(runner["metadata"]["namespace"], template["metadata"]["namespace"])
        self.assertEqual(runner["metadata"]["name"], spec["serviceAccountName"])
        self.assertEqual(template["kind"], "WorkflowTemplate")
        self.assertEqual(native["namespace"], template["metadata"]["namespace"])
        self.assertEqual(native["serviceAccountName"], spec["serviceAccountName"])
        self.assertEqual(stack["workflowRef"]["name"], template["metadata"]["name"])
        self.assertEqual(stack["lifecycle"]["deletionPolicy"], "Retain")
        self.assertEqual(pvc["kind"], "PersistentVolumeClaim")
        self.assertEqual(pvc["metadata"]["namespace"], template["metadata"]["namespace"])
        volumes = {v["name"]: v for v in spec["volumes"]}
        self.assertEqual(volumes["backend"]["persistentVolumeClaim"]["claimName"], pvc["metadata"]["name"])
        workspace, = spec["volumeClaimTemplates"]
        self.assertEqual(workspace["metadata"]["name"], "workspace")
        self.assertEqual(spec["volumeClaimGC"]["strategy"], "OnWorkflowCompletion")
        for claim in (pvc, workspace):
            self.assertNotIn("storageClassName", claim["spec"])
            self.assertEqual(claim["spec"]["resources"]["requests"]["storage"], "1Gi")
        steps = {t["name"]: t for t in spec["templates"]}
        for step in ("plan", "apply"):
            mounts = {m["name"]: m["mountPath"] for m in steps[step]["container"]["volumeMounts"]}
            self.assertEqual((mounts["backend"], mounts["workspace"]), ("/state", "/workspace"))
        self.assertEqual(stack["sourceRef"]["path"], "website/static/examples/eks-lab/terraform/pvc-security-group")
        self.assertIn('backend "local"', (lab / "terraform/pvc-security-group/main.tf").read_text())
        self.assertIn('-backend-config="path=$state"', raw)
        self.assertNotIn("-backend-config=bucket", raw)
        self.assertNotIn("s3://", raw)
        self.assertIn('backend "s3"', (lab / "terraform/security-group/main.tf").read_text())
        self.assertIn("use_lockfile=true", (lab / "quickstart-manual.yaml").read_text())
