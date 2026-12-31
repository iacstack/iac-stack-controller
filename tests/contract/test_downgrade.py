"""No test calls Helm or writes to an API. Exercise the actual transition function."""
from argparse import Namespace
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

SPEC = spec_from_file_location("downgrade", Path(__file__).resolve().parents[2] / "scripts/downgrade-controller.py")
guard = module_from_spec(SPEC)
SPEC.loader.exec_module(guard)


def metadata(name):
    return dict(name=name, uid=name + "-id", resourceVersion="1")


def listing(*items):
    return dict(metadata={}, items=list(items))


def inventory():
    release = metadata("controller")
    release.update(namespace="platform", generation=2, annotations={
        "meta.helm.sh/release-name": "controller", "meta.helm.sh/release-namespace": "platform"})
    data = {
        "/api/v1/namespaces": listing(dict(metadata=metadata("kube-system")), dict(metadata=metadata("platform"))),
        "/apis/apps/v1/namespaces/platform/deployments/controller":
            dict(metadata=release, spec=dict(replicas=0), status=dict(observedGeneration=2)),
    }
    crds = []
    for kind in (*guard.BASE, guard.PARENTS):
        versions = [dict(name="v1alpha1", served=True, storage=True)]
        if kind != guard.PARENTS:
            versions.append(dict(name="v1beta1", served=True, storage=False))
        crds.append(dict(metadata=metadata(kind), spec=dict(group="iacstack.io", names=dict(plural=kind), versions=versions),
                         status=dict(storedVersions=["v1alpha1"], conditions=[dict(type="Established", status="True")])))
        data["/apis/iacstack.io/v1alpha1/" + kind] = data["/apis/iacstack.io/v1beta1/" + kind] = listing()
    data["/apis/apiextensions.k8s.io/v1/customresourcedefinitions"] = listing(*crds)
    stack = dict(metadata=dict(metadata("web"), namespace="platform"), spec={},
                 status=dict(execution=dict(closure="Confirmed", workflowUID="owner", finishedAt="2026-01-01T00:00:00Z")))
    data["/apis/iacstack.io/v1alpha1/iacstacks"]["items"].append(stack)
    return data, stack


class Guard(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "Chart.yaml").write_text("name: iacstack-controller\nversion: 0.8.7\n")
        self.calls = []

    def attempt(self, case):
        args = Namespace(release="controller", namespace="platform", context="current", exclusive=True,
                         cluster_uid="kube-system-id", receipt=self.root / case, chart=self.root)
        # Evidence is outside the immutable chart directory.
        args.chart = self.root / "chart"
        args.chart.mkdir(exist_ok=True)
        (args.chart / "Chart.yaml").write_bytes((self.root / "Chart.yaml").read_bytes())
        data, stack = inventory()
        state = stack["status"]
        if case == "parent":
            data["/apis/iacstack.io/v1alpha1/" + guard.PARENTS]["items"].append(stack)
        if case == "child":
            stack["metadata"]["annotations"] = {"iacstack.io/composition-uid": "old"}
        if case == "finalizer":
            stack["metadata"]["finalizers"] = ["iacstack.io/composition-protection"]
        if case == "check":
            state["check"] = {"phase": "Reserved"}
        if case == "v2":
            state["outputContractV2"] = {"delivery": {"started": True}}
        if case == "delivery":
            state["outputEvidence"] = {"dispatchReason": "DeliveryUnknown"}
        if case == "request":
            data["/apis/iacstack.io/v1alpha1/iacstackcheckrequests"]["items"].append(dict(
                metadata=dict(metadata("check"), namespace="platform"), spec={"upstream": {"version": "v2"}},
                status=dict(phase="Succeeded")))
        if case == "legacy":
            state["executionHistory"] = {}
        if case == "filter":
            stack["spec"]["dependsOn"] = [{"checkOutputKeys": ["db"]}]
        if case == "uncertain":
            state["execution"]["closure"] = "Unknown"
        if case == "claim":
            state["claim"] = {"uid": "other", "workflowUID": "other"}
        if case == "incomplete":
            data["/api/v1/namespaces"]["metadata"]["continue"] = "page"
        if case == "pause":
            args.exclusive = False
        if case == "cluster":
            args.cluster_uid = "other"
        if case == "version":
            (args.chart / "Chart.yaml").write_text("name: iacstack-controller\nversion: 0.7.0\n")
        if case == "storage":
            data["/apis/apiextensions.k8s.io/v1/customresourcedefinitions"]["items"][0]["status"]["storedVersions"] = ["v1beta1"]
        reads = []
        def read(path):
            if case == "forbidden" and path.endswith("/iacstackapprovals"):
                raise PermissionError()
            if case == "race" and path == "/api/v1/namespaces" and reads:
                stack["metadata"]["resourceVersion"] = "2"
            reads.append(path)
            return deepcopy(data[path])

        def invoke(command, **kwargs):
            self.calls.append(command)
            return Namespace(returncode=0)

        guard.transition(args, read, invoke, b"{}")
        self.assertEqual(reads.count("/api/v1/namespaces"), 2)
        self.assertEqual(args.receipt.stat().st_mode & 0o777, 0o600)

    def test_refusals(self):
        for case in ("parent", "child", "finalizer", "check", "v2", "delivery", "request", "legacy", "filter",
                     "uncertain", "claim", "incomplete", "pause", "cluster", "version", "storage", "forbidden", "race"):
            with self.subTest(case=case):
                with self.assertRaises((guard.Refusal, PermissionError)):
                    self.attempt(case)
                self.assertEqual(self.calls, [])
                print("PASS preflight", case, "helm calls", len(self.calls))

    def test_compatible(self):
        self.attempt("compatible")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][:3], ["helm", "upgrade", "controller"])
        self.assertIn("--reset-values", self.calls[0])


if __name__ == "__main__":
    unittest.main()
