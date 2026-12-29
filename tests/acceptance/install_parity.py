"""Compare effective controller install permissions, not Helm resource names."""

from pathlib import Path
import json
import subprocess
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
    expected = {"iacstack" + name + ".iacstack.io" for name in (
        "s", "approvals", "reconcilerequests", "runrequests", "claims", "retryrequests", "checkrequests")}
    if set(crds) != expected or any(spec["scope"] != "Namespaced" for spec in crds.values()):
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
                         "charts/iacstack-controller", "--namespace", "platform-system", "--include-crds",
                         "--set", "controller.watchAllNamespaces=false",
                         "--values", "website/static/examples/quickstart/controller-config.yaml")
        kustomize = documents("kubectl", "kustomize", "config")

        self.assertEqual(crd_specs(helm), crd_specs(kustomize))
        self.assertEqual(bound_rules(helm), bound_rules(kustomize))
        self.assertEqual({d["kind"] for d in helm if d["kind"] in RBAC_KINDS}, {"Role", "RoleBinding"})
        self.assertEqual({d["kind"] for d in kustomize if d["kind"] in RBAC_KINDS}, {"Role", "RoleBinding"})


    def test_cluster_default_grants_only_controller_contract(self):
        helm = documents("helm", "template", "iacstack-controller",
                         "charts/iacstack-controller", "--namespace", "platform-system", "--include-crds")
        restricted = documents("kubectl", "kustomize", "config")
        self.assertEqual(crd_specs(helm), crd_specs(restricted))
        grants = bound_rules(helm)
        argo = ("RoleBinding", "argo", "ServiceAccount", "", "platform-system", "iacstack-controller")
        self.assertEqual(set(grants), {
            argo,
            ("ClusterRoleBinding", "", "ServiceAccount", "", "platform-system", "iacstack-controller"),
            ("RoleBinding", "platform-system", "ServiceAccount", "", "platform-system", "iacstack-controller"),
        })
        cluster_rules = [dict(rule) for identity, rules in grants.items()
                         if identity[0] == "ClusterRoleBinding" for rule in rules]
        self.assertEqual({(rule["apiGroups"], rule["resources"], rule["verbs"])
                          for rule in cluster_rules}, {
            (("iacstack.io",), ("iacstackapprovals",), ("get",)),
            (("iacstack.io",), ("iacstackclaims", "iacstackretryrequests"), ("get", "list", "watch")),
            (("iacstack.io",), ("iacstackcheckrequests",), ("create", "get", "list", "watch")),
            (("iacstack.io",), ("iacstackcheckrequests/status", "iacstackretryrequests/status"), ("update",)),
            (("iacstack.io",), ("iacstackreconcilerequests",), ("get", "list", "watch")),
            (("iacstack.io",), ("iacstackrunrequests",), ("get", "list", "watch")),
            (("iacstack.io",), ("iacstackrunrequests/status",), ("update",)),
            (("iacstack.io",), ("iacstacks",), ("get", "list", "patch", "update", "watch")),
            (("iacstack.io",), ("iacstacks/status",), ("update",)),
            (("",), ("events",), ("create", "patch")),
        })
        self.assertTrue(all(set(rule) == {"apiGroups", "resources", "verbs"} for rule in cluster_rules))
        # ADR 0031 scopes runs, templates and the named account to Argo.
        def rule(group, resource, verbs, **extra):
            return tuple(sorted(dict(apiGroups=(group,), resources=(resource,),
                                     verbs=tuple(sorted(verbs.split())), **extra).items()))

        self.assertEqual(grants[argo], {
            rule("argoproj.io", "workflows", "create get list patch watch"),
            rule("argoproj.io", "workflowtemplates", "get list watch"),
            rule("", "serviceaccounts", "get", resourceNames=("iacstack-runner",)),
        })
        election = ("RoleBinding", "platform-system", "ServiceAccount", "", "platform-system", "iacstack-controller")
        self.assertEqual(grants[election], {
            rule("coordination.k8s.io", "leases", "get list watch create update patch"),
        })


    def test_native_permissions_follow_installed_engines(self):
        example = yaml.safe_load((ROOT / "examples/tekton/mixed.yaml").read_text())
        for mixed in (False, True):
            aliases = example["workflows"][:2 if mixed else 1]
            with self.subTest(mixed=mixed):
                docs = documents("helm", "template", "iacstack-controller",
                                 "charts/iacstack-controller", "--namespace", "platform-system",
                                 "--set", "controller.watchAllNamespaces=false",
                                 "--set", "defaultWorkflow=" + aliases[0]["name"],
                                 "--set-json", "workflows=" + json.dumps(aliases))
                rules = bound_rules(docs)
                self.assertTrue(all(k[0] == "RoleBinding" for k in rules))
                native = {(k[1], r["apiGroups"], r["resources"], r["verbs"])
                          for k, group in rules.items() for r in map(dict, group)
                          if r["apiGroups"] in (("argoproj.io",), ("tekton.dev",))}
                ns = "iacstack-execution"
                expected = {
                    (ns, ("tekton.dev",), ("pipelines",), ("get",)),
                    (ns, ("tekton.dev",), ("pipelineruns",), ("create", "get", "list", "patch", "watch")),
                    (ns, ("tekton.dev",), ("customruns", "taskruns"), ("get", "list", "watch")),
                    (ns, ("tekton.dev",), ("customruns/status",), ("update",)),
                }
                if mixed:
                    expected.add((ns, ("argoproj.io",), ("workflows",), ("create", "get", "list", "patch", "watch")))
                self.assertEqual(native, expected)


if __name__ == "__main__":
    unittest.main()
