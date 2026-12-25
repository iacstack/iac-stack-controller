import importlib.util
from pathlib import Path
import unittest
import hashlib
import json
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cycle", ROOT / ".github/ci/release-cycle.py")
cycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cycle)


class ProducerTests(unittest.TestCase):
    def test_only_successful_build_of_the_selected_version_and_attempt(self):
        producer = dict(version="v1.2.3", producerRunID=11, producerAttempt=1, controlPlaneSHA="a"*40)
        repo = dict(full_name=cycle.g["REPO"])
        run = dict(id=11, path=cycle.WORKFLOW, event="workflow_dispatch", repository=repo, head_repository=repo,
                   head_sha="a"*40, head_branch="main", status="completed", conclusion="success")
        jobs = {"jobs": [dict(name="Private release / stage", conclusion="success")]}
        def api(path):
            return run if path == "actions/runs/11" else jobs
        with patch.dict(cycle.g, read=lambda _: producer, gh=api):
            cycle.verify_producer(ROOT, "v1.2.3")
            jobs["jobs"][0]["conclusion"] = "skipped"
            with self.assertRaises(ValueError):
                cycle.verify_producer(ROOT, "v1.2.3")
            run["head_branch"] = "fork"
            with self.assertRaises(ValueError):
                cycle.verify_producer(ROOT, "v1.2.3")

    def test_cloud_scope_requires_explicit_review(self):
        import runpy
        fixture = runpy.run_path(str(ROOT / "tests/release/test_release_gate.py"))
        gate = fixture["g"]
        scope = fixture["fixture"]()[0]
        scope["qualification"] = [r for r in scope["qualification"] if r["environment"] == "Kind"]
        with self.assertRaises(ValueError):
            gate.scope_check(scope, fixture["V"], fixture["S"])
        scope["cloudScope"] = dict(decision="out-of-scope", reason="Docs and toolchain only",
                                   providerInputsChanged=False)
        gate.scope_check(scope, fixture["V"], fixture["S"])
        scope["cloudScope"]["providerInputsChanged"] = True
        with self.assertRaises(ValueError):
            gate.scope_check(scope, fixture["V"], fixture["S"])

    def test_attestation_must_reference_runtime_and_contain_packages(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def layout(image, packages):
                folder = root / image / "blobs/sha256"
                folder.mkdir(parents=True, exist_ok=True)
                def blob(data):
                    raw = json.dumps(data).encode()
                    value = hashlib.sha256(raw).hexdigest()
                    (folder / value).write_bytes(raw)
                    return "sha256:" + value
                runtime = blob({"layers": []})
                layers = []
                for kind, predicate in [("https://spdx.dev/Document", dict(spdxVersion="SPDX-2.3", packages=packages)),
                                        ("https://slsa.dev/provenance/v1", dict(buildDefinition={"x": 1}, runDetails={"x": 1}))]:
                    layers.append(dict(mediaType="application/vnd.in-toto+json",
                                       digest=blob(dict(predicateType=kind, predicate=predicate))))
                return blob({"manifests": [dict(platform=dict(os="linux", architecture="amd64"), digest=runtime),
                            dict(digest=blob(dict(layers=layers)), annotations={
                                "vnd.docker.reference.type": "attestation-manifest",
                                "vnd.docker.reference.digest": runtime})]})
            digests = {k: layout(k, [{"name": k}]) for k in ("controller", "runner-terraform", "runner-opentofu")}
            cycle.verify_image_attestations(root, digests)
            digests["runner-terraform"] = layout("runner-terraform", [])
            with self.assertRaisesRegex(ValueError, "runner-terraform"):
                cycle.verify_image_attestations(root, digests)


class PluginDistributionTests(unittest.TestCase):
    def setUp(self):
        self.plugin = cycle.g["plugin"]
        self.scope = dict(version="v1.2.3", candidateSHA="a"*40, candidateTree="b"*40,
                          cliPlatforms=["linux/amd64", "darwin/arm64", "windows/amd64"])
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name).resolve()
        self.bundle = self.folder / "bundle"
        self.bundle.mkdir()

    def fixture(self):
        # Exercise packaging and its allowlist using inert data, without compiling.
        def stub(command, **kwargs):
            if command[0] == "go":
                Path(command[command.index("-o") + 1]).write_bytes(b"inert fixture")
            else:
                target = Path(command[2])
                target.mkdir()
                (target / "NOTICE").write_bytes(b"fixture notice")

        env = dict(GITHUB_RUN_ID="77", GITHUB_RUN_ATTEMPT="1")
        with patch("subprocess.run", side_effect=stub), patch("subprocess.check_output", return_value=b"go toolchain"):
            self.plugin["package"](ROOT, self.bundle, self.scope, env)
        return self.plugin["asset_hashes"](self.bundle, self.scope)

    def test_archive_contents_and_krew_pin(self):
        import zipfile
        assets = self.fixture()
        self.assertEqual(len(assets), 4)
        manifest = cycle.g["read"](self.bundle / "iacstack.yaml")
        for entry in manifest["spec"]["platforms"]:
            name = entry["uri"].split("/")[-1]
            self.assertEqual(entry["sha256"], assets[name])
            with zipfile.ZipFile(self.bundle / "kubectl-plugin" / name) as archive:
                self.assertEqual(set(archive.namelist()), {entry["bin"], "legal/NOTICE", "go-build.txt", "provenance.json"})
                self.assertEqual(json.loads(archive.read("provenance.json"))["source"], self.scope["candidateSHA"])
        (self.bundle / "kubectl-plugin/private.log").write_bytes(b"private")
        with self.assertRaisesRegex(ValueError, "asset set"):
            self.plugin["asset_hashes"](self.bundle, self.scope)

    def test_each_platform_needs_exact_acceptance(self):
        assets = self.fixture()
        write = cycle.g["write"]
        write(self.folder / "acceptance-inputs.json", dict(cliAssets=assets))
        (self.folder / "reports").mkdir()
        reports = {}
        for target in self.scope["cliPlatforms"]:
            name = self.plugin["filename"](self.scope["version"], target)
            report = dict(version=self.scope["version"], platform=target, candidateSHA=self.scope["candidateSHA"],
                          assetSHA256=assets[name], status="PASS", pluginDiscovered=True,
                          helpVerified=True, versionVerified=True, cleanInstall=True)
            digest = cycle.g["digest"](cycle.g["encode"](report))
            write(self.folder / "reports" / digest, report)
            reports[target] = digest
        verify = cycle.g["plugin_receipts"]
        self.assertEqual(verify(self.folder, self.scope, dict(cliReports=reports)), assets)
        reports["linux/amd64"] = reports["windows/amd64"]
        with self.assertRaisesRegex(ValueError, "stale"):
            verify(self.folder, self.scope, dict(cliReports=reports))
        (self.bundle / "kubectl-plugin" / name).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify(self.folder, self.scope, dict(cliReports=reports))

    def test_g1_bounds_and_new_g2_review(self):
        import runpy
        for selected in ([], ["linux/amd64"] * 2, ["bad/target"]):
            with self.assertRaises(ValueError):
                self.plugin["platforms"](dict(cliPlatforms=selected))
        fixture = runpy.run_path(str(ROOT / "tests/release/test_release_gate.py"))
        *_, packet, review = fixture["fixture"]()
        packet["cliAssets"] = self.fixture()
        with self.assertRaisesRegex(ValueError, "standalone plugin"):
            cycle.g["review_check"](review, fixture["H"], packet)
        review["standaloneCLIReviewed"] = True
        cycle.g["review_check"](review, fixture["H"], packet)

    def test_resume_partial_upload_requires_exact_matching_bytes(self):
        check = cycle.delivery["verify_assets"]
        assets = self.fixture()
        items = [dict(name=name, digest="sha256:" + digest, state="uploaded") for name, digest in assets.items()]
        check(items, assets)
        check(items[:-1], assets, partial=True)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            check(items[:-1], assets)
        for dirty in [dict(name="private.json"), dict(digest="sha256:" + "0"*64), dict(state="starter")]:
            with self.assertRaisesRegex(ValueError, "transfer assets"):
                check([dict(items[0], **dirty)], assets, partial=True)
