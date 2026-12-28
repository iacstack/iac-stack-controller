# SPDX-License-Identifier: Apache-2.0
"""Exercise private OCI layout assembly without building or publishing images."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
oci = runpy.run_path(str(ROOT / ".github/ci/native-oci.py"))
SHA = "1" * 40


def make_layout(layout, arch, bad_subject=False):
    folder = layout / "blobs/sha256"
    folder.mkdir(parents=True)

    def blob(data):
        raw = oci["encode"](data)
        digest = hashlib.sha256(raw).hexdigest()
        (folder / digest).write_bytes(raw)
        return dict(digest="sha256:" + digest, size=len(raw))

    config = blob(dict(os="linux", architecture=arch, config=dict(Labels={
        "org.opencontainers.image.revision": SHA, "org.opencontainers.image.version": "v0.8.6"})))
    image = blob(dict(config=config, layers=[blob({"test": arch})]))
    image["platform"] = dict(os="linux", architecture=arch)
    layers = []
    for kind, payload in [
        ("https://spdx.dev/Document", dict(spdxVersion="SPDX-2.3", packages=[{"name": "test"}])),
        ("https://slsa.dev/provenance/v1", dict(buildDefinition={"test": 1}, runDetails={"test": 1})),
    ]:
        subject = "2" * 64 if bad_subject else image["digest"][7:]
        proof = blob(dict(predicateType=kind, predicate=payload, subject=[dict(digest={"sha256": subject})]))
        layers.append(dict(proof, mediaType="application/vnd.in-toto+json"))
    attestation = blob(dict(config=blob({}), layers=layers))
    attestation["annotations"] = {"vnd.docker.reference.type": "attestation-manifest",
                                  "vnd.docker.reference.digest": image["digest"]}
    root = blob(dict(manifests=[image, attestation]))
    (layout / "index.json").write_text(json.dumps({"manifests": [root]}))
    return folder / config["digest"][7:]


@patch.dict(os.environ, GITHUB_SHA=SHA)
class NativeIndex(unittest.TestCase):
    def test_native_package_arch_and_source_coverage(self):
        with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
            from source_artifact_inventory import package_rows
            source = runpy.run_path(str(ROOT / "scripts/collect-native-runner-sources.py"))
        fields = "Package: test\nVersion: 1.0\nArchitecture: arm64\nStatus: install ok installed\n"
        with self.assertRaisesRegex(ValueError, "architecture"):
            package_rows(fields, lambda _: b"copyright")
        packages = package_rows(fields, lambda _: b"copyright", arch="arm64")
        self.assertEqual(packages[0]["architecture"], "arm64")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "index.json"
            path.write_bytes(oci["encode"](source["inputs"](source["ROOT"])))
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                source["tools"]["load_index"](path)
            data, _ = source["tools"]["load_index"](path, native=True)
            self.assertEqual(len(data["files"]), 415)
            self.assertTrue(all(set(row["platforms"]) == {"linux/amd64", "linux/arm64"} for row in data["files"]))

    def test_join_preserves_each_manifest_and_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for arch in oci["ARCHES"]:
                for name in oci["TARGETS"]:
                    make_layout(base / arch / name, arch)
            oci["assemble"](base, base / "joined")
            for name in oci["TARGETS"]:
                layout = base / "joined" / name
                root, = json.loads((layout / "index.json").read_bytes())["manifests"]
                raw = (layout / "blobs/sha256" / root["digest"][7:]).read_bytes()
                self.assertEqual("sha256:" + hashlib.sha256(raw).hexdigest(), root["digest"])
                parts = {arch: oci["inspect"](base / arch / name, arch)[1] for arch in oci["ARCHES"]}
                self.assertEqual(raw, oci["combine"](parts))
                self.assertEqual(len(json.loads(raw)["manifests"]), 4)
                with self.assertRaises(ValueError):
                    oci["combine"]({"amd64": parts["amd64"]})
                with self.assertRaises(ValueError):
                    oci["combine"](dict.fromkeys(oci["ARCHES"], parts["amd64"]))

    def test_reject_wrong_architecture_subject_and_tampered_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config = make_layout(base / "good", "arm64")
            make_layout(base / "bad", "arm64", bad_subject=True)
            with self.assertRaises(ValueError):
                oci["inspect"](base / "good", "amd64")
            with self.assertRaisesRegex(ValueError, "Wrong subject"):
                oci["inspect"](base / "bad", "arm64")
            config.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "blob mismatch"):
                oci["inspect"](base / "good", "arm64")


if __name__ == "__main__":
    unittest.main()
