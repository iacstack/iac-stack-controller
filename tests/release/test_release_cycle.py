import copy
import importlib.util
from pathlib import Path
import unittest
import hashlib
import json
import tempfile
import zipfile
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
            with self.assertRaisesRegex(ValueError, "Missing successful native producer"):
                cycle.verify_producer(ROOT, "v1.2.3")
            jobs["jobs"].extend(dict(name="Private release / native / " + arch, conclusion="success")
                                for arch in ("amd64", "arm64"))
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
                          cliPlatforms=[f"{os}/{arch}" for os in ("linux", "darwin", "windows")
                                        for arch in ("amd64", "arm64")])
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.folder = Path(workspace.name).resolve()
        self.bundle = self.folder / "bundle"
        self.bundle.mkdir()

    def fixture(self):
        # Exercise packaging and its allowlist using inert data, without compiling.
        def stub(command, **kwargs):
            env = kwargs["env"]
            self.assertEqual(env["CGO_ENABLED"], "0")
            if command[0] == "go":
                self.assertIn("-s -w -X main.version=v1.2.3", command)
                path = Path(command[command.index("-o") + 1])
                path.write_bytes(f"inert {env['GOOS']}/{env['GOARCH']}".encode())
            else:
                self.assertEqual(command[1], "scripts/collect-licenses.sh")
                for name in self.plugin["REQUIRED_NOTICES"]:
                    path = Path(command[2]).parent / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(b"fixture notice")

        def metadata(command, **kwargs):
            env = kwargs["env"]
            return (f"{command[-1]}: go1.26\n"
                    "\tpath\tgithub.com/iacstack/iac-stack-controller/cmd/iacstack\n"
                    f"\tbuild\tGOOS={env['GOOS']}\n\tbuild\tGOARCH={env['GOARCH']}\n"
                    "\tbuild\tCGO_ENABLED=0\n").encode()

        env = dict(GITHUB_RUN_ID=getattr(self, "run_id", "77"), GITHUB_RUN_ATTEMPT=getattr(self, "attempt", "1"))
        with patch("subprocess.run", side_effect=stub), patch("subprocess.check_output", side_effect=metadata):
            self.plugin["package"](ROOT, self.bundle, self.scope, env)
        return self.plugin["asset_hashes"](self.bundle, self.scope)

    def test_archive_contents_and_krew_pin(self):
        assets = self.fixture()
        folder = self.bundle / "kubectl-plugin"
        self.assertEqual(len(assets), 8)
        manifest = cycle.g["read"](folder / "iacstack.yaml")
        self.assertEqual(manifest["metadata"], {"name": "iacstack"})
        self.assertEqual(manifest["spec"]["version"], self.scope["version"])
        self.assertTrue(manifest["spec"]["description"])
        self.assertEqual(len(manifest["spec"]["platforms"]), 6)
        selectors = []
        for entry in manifest["spec"]["platforms"]:
            labels = entry["selector"]["matchLabels"]
            system, arch = labels["os"], labels["arch"]
            target = system + "/" + arch
            selectors.append(target)
            name = f"kubectl-iacstack-v1.2.3-{system}-{arch}.zip"
            self.assertEqual(entry["uri"], "https://github.com/iacstack/iac-stack-controller/releases/download/v1.2.3/" + name)
            self.assertEqual(entry["sha256"], hashlib.sha256((folder / name).read_bytes()).hexdigest())
            self.assertEqual(entry["bin"], "kubectl-iacstack.exe" if system == "windows" else "kubectl-iacstack")
            self.assertNotIn("files", entry)  # retain the complete legal tree
            with zipfile.ZipFile(folder / name) as archive:
                self.assertEqual(set(archive.namelist()), {entry["bin"], "go-build.txt", "provenance.json"}
                                 | self.plugin["REQUIRED_NOTICES"])
                proof = json.loads(archive.read("provenance.json"))
                self.assertEqual(proof["source"], self.scope["candidateSHA"])
                self.assertEqual(proof["binarySHA256"], hashlib.sha256(archive.read(entry["bin"])).hexdigest())
                self.assertNotIn(str(self.folder).encode(), archive.read("go-build.txt"))
        self.assertCountEqual(selectors, self.scope["cliPlatforms"])
        self.assertEqual(hashlib.sha256((folder / "iacstack.yaml").read_bytes()).hexdigest(), assets["iacstack.yaml"])
        self.assertIn(assets["iacstack.yaml"] + "  iacstack.yaml", (folder / self.plugin["CHECKSUMS"]).read_text())
        (folder / "private.log").write_bytes(b"private")
        with self.assertRaisesRegex(ValueError, "asset set"):
            self.plugin["asset_hashes"](self.bundle, self.scope)

    def test_krew_rejects_changed_url_even_with_new_checksums(self):
        self.scope["cliPlatforms"] = ["linux/amd64"]
        assets = self.fixture()
        folder = self.bundle / "kubectl-plugin"
        path = folder / "iacstack.yaml"
        self.assertEqual(len(cycle.g["read"](path)["spec"]["platforms"]), 1)
        path.write_bytes(path.read_bytes().replace(b"v1.2.3/", b"latest/"))
        assets["iacstack.yaml"] = self.plugin["checksum"](path)
        del assets[self.plugin["CHECKSUMS"]]
        (folder / self.plugin["CHECKSUMS"]).write_bytes(self.plugin["checksum_list"](assets))
        with self.assertRaisesRegex(ValueError, "Krew manifest"):
            self.plugin["asset_hashes"](self.bundle, self.scope)

    def test_plugin_validation_checks_actual_archive(self):
        self.scope["cliPlatforms"] = ["linux/amd64"]
        self.fixture()
        original = next((self.bundle / "kubectl-plugin").glob("*.zip"))
        verify = self.plugin["verify_archive"]
        with self.assertRaisesRegex(ValueError, "provenance"):
            verify(original, self.scope, "linux/amd64", 77, 2)
        with zipfile.ZipFile(original) as archive:
            for field, value, error in (("legal/NOTICE", b"", "notices"), ("go-build.txt", b"other", "metadata"),
                                        ("kubectl-iacstack", b"other", "provenance"),
                                        ("legal/../private", b"leak", "Unexpected")):
                modified = self.folder / "modified.zip"
                with zipfile.ZipFile(modified, "w") as out:
                    for i in archive.infolist():
                        content = archive.read(i)
                        out.writestr(copy.copy(i),
                                     value if i.filename == field else content)
                    if field not in archive.namelist():
                        out.writestr(field, value)
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                    verify(modified, self.scope, "linux/amd64", 77, 1)

    def test_promoted_receipt_includes_g2_cli_assets_for_latest(self):
        approved = dict(manifestSHA256="a"*64, reviewSHA256="b"*64, packetSHA256="c"*64, cliAssets=self.fixture())
        receipt = cycle.g["promotion_receipt"]({}, approved, "d"*40, {})
        self.assertEqual(receipt["cliAssets"], approved["cliAssets"])
        self.assertEqual(receipt["packet_sha256"], approved["packetSHA256"])
        self.assertEqual(receipt["main_sha"], "d"*40)

    def test_each_platform_needs_exact_acceptance(self):
        assets = self.fixture()
        write = cycle.g["write"]
        write(self.folder / "acceptance-inputs.json", dict(cliAssets=assets))
        write(self.folder / "producer.json", dict(producerRunID=77, producerAttempt=1))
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
        for selected in ([], ["linux/amd64"] * 2, ["bad/target"], [{}]):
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
