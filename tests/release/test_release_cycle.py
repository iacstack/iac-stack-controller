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
