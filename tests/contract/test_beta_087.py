"""Portable API, chart and inventory regression tests for the beta transition."""
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "charts/iacstack-controller"


class BetaContract(unittest.TestCase):
    def test_all_served_schemas(self):
        sources = list((ROOT / "config/crd").glob("*.yaml"))
        self.assertEqual(len(sources), 7)
        optional = ROOT / "config/optional/iacstackcomposition.yaml"
        self.assertFalse((CHART / "crds" / optional.name).exists())
        for source in sources + [optional]:
            self.assertEqual(source.read_bytes(), (CHART / ("optional" if source == optional else "crds") / source.name).read_bytes())
            a, b = yaml.safe_load(source.read_text())["spec"]["versions"]
            self.assertEqual((a["name"], a["storage"], b["name"], b["storage"]),
                             ("v1alpha1", False, "v1beta1", True))
            self.assertTrue(a["served"] and b["served"])
            self.assertEqual(dict(a, name=b["name"], storage=True), b)

    @unittest.skipUnless(shutil.which("helm"), "requires Helm")
    def test_default_and_upgrade(self):
        def render(*flags, ok=True):
            p = subprocess.run(["helm", "template", "stack", str(CHART), "-n", "system", *flags],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode == 0, ok, p.stderr)
            if not ok:
                return
            objects = [obj for obj in yaml.safe_load_all(p.stdout) if obj]
            config = next(o for o in objects if o["kind"] == "ConfigMap")
            return yaml.safe_load(config["data"]["controller-config.yaml"]), objects

        config, objects = render()
        self.assertEqual(config["workflows"], [])
        self.assertEqual(config["nativeWorkflows"], [dict(engine="argo", namespace="argo",
                              stackNamespace="*", serviceAccountName="iacstack-runner")])
        self.assertEqual(config["controller"]["stackNamespace"], "system")
        config, objects = render("--set", "argo.namespace=other,argo.serviceAccountName=custom")
        self.assertEqual(config["nativeWorkflows"][0]["namespace"], "other")
        self.assertNotIn("argo", [o["metadata"].get("namespace") for o in objects])
        self.assertTrue(any(o["kind"] == "Role" and o["metadata"]["namespace"] == "other"
                            and any(r.get("resourceNames") == ["custom"] for r in o["rules"])
                            for o in objects))
        render("--is-upgrade", ok=False)
        legacy, _ = render("--is-upgrade", "-f", str(ROOT / "examples/legacy-085-values.yaml"))
        self.assertNotIn("nativeWorkflows", legacy)
        self.assertEqual(legacy["defaultWorkflow"], "iacstack")
        self.assertEqual(legacy["workflows"][0]["serviceAccountName"], "iacstack-executor")

    def test_cli_legal_mapping(self):
        release = runpy.run_path(str(ROOT / ".github/ci/release-cli.py"))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for module in ["a", "b", "c"]:
                dest = root / "legal/third-party" / module
                dest.mkdir(parents=True)
                (dest / "LICENSE").write_text("terms" if module != "c" else "specific")
                (dest / "NOTICE").write_text("identical attribution")
            index = release["compact_cli_notices"](root)
            self.assertEqual(list(index), ["legal/third-party/b/LICENSE"])
            self.assertEqual(len(list(root.rglob("NOTICE"))), 3)
            self.assertEqual(len(list(root.rglob("LICENSE"))), 2)
