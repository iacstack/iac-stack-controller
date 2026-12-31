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


def make_layout(layout, arch, bad_subject=False, version="v0.8.6"):
    folder = layout / "blobs/sha256"
    folder.mkdir(parents=True)

    def blob(data):
        raw = oci["encode"](data)
        digest = hashlib.sha256(raw).hexdigest()
        (folder / digest).write_bytes(raw)
        return dict(digest="sha256:" + digest, size=len(raw))

    config = blob(dict(os="linux", architecture=arch, config=dict(Labels={
        "org.opencontainers.image.revision": SHA, "org.opencontainers.image.version": version})))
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


@patch.dict(os.environ, GITHUB_SHA=SHA, VERSION="v0.8.6")
class NativeIndex(unittest.TestCase):
    def test_native_release_boundary_and_labels(self):
        gate = runpy.run_path(str(ROOT / ".github/ci/release-gate.py"))
        self.assertNotIn("runner-ansible", gate["targets_for"]("v0.8.5"))
        for version in ("v0.8.6", "v0.8.7", "v0.8.10", "v0.9.0", "v1.0.0"):
            self.assertEqual(gate["targets_for"](version), set(oci["TARGETS"]) | {"chart"})
        for bad in ("latest", "v0.8.07", "0.8.7", "v0.8.7 "):
            with self.assertRaises(ValueError):
                gate["targets_for"](bad)
        with tempfile.TemporaryDirectory() as tmp:
            layout = Path(tmp) / "controller"
            make_layout(layout, "arm64", version="v0.8.7")
            oci["inspect"](layout, "arm64", version="v0.8.7")
            with self.assertRaisesRegex(ValueError, "Image identity mismatch"):
                oci["inspect"](layout, "arm64", version="v0.8.6")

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

            full = source["delivery_index"](source["ROOT"])
            path.write_bytes(source["serialized"](full))
            source["tools"]["load_index"](path, native=True)
            self.assertEqual(set(full["expectedArtifacts"]),
                             {a + "/" + t for a in oci["ARCHES"] for t in oci["TARGETS"]})
            pins = {(c["sourcePackage"], c["sourceVersion"]) for c in full["components"]}
            self.assertEqual(pins, {(r["sourcePackage"], r["sourceVersion"])
                                   for pkgs in full["expectedArtifacts"].values() for pkg in pkgs
                                   for r in (pkg, *pkg["builtUsing"], *pkg["staticBuiltUsing"])})
            self.assertTrue(all(row["copyrightSHA256"] for pkgs in full["expectedArtifacts"].values()
                                for row in pkgs))

    def test_controller_scan_cannot_be_replayed_on_another_cpu(self):
        gate = runpy.run_path(str(ROOT / ".github/ci/release-gate.py"))
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            folder = bundle / "native/arm64"
            folder.mkdir(parents=True)
            (folder / "controller-inventory.json").write_bytes(oci["encode"](
                dict(platform="linux/arm64", config="arm")))
            scan = dict(platform="linux/arm64", digest="index", status="PASS", critical=0, highFixable=0)
            manifest = dict(digests=dict(controller="index"))
            gate["check_scan_platform"](bundle, "arm64", scan, {"Metadata": {"ImageID": "arm"}}, manifest)
            with self.assertRaises(ValueError):
                gate["check_scan_platform"](bundle, "arm64", scan, {"Metadata": {"ImageID": "x64"}}, manifest)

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
                for arch in oci["ARCHES"]:
                    _, actual = oci["inspect"](layout, arch, joined=True, expected=root["digest"], revision=SHA)
                    self.assertEqual(actual, parts[arch])
                with self.assertRaisesRegex(ValueError, "Unexpected OCI index"):
                    oci["inspect"](layout, "arm64", joined=True, expected="sha256:" + "0" * 64)
                self.assertEqual(raw, oci["combine"](parts))
                self.assertEqual(len(json.loads(raw)["manifests"]), 4)
                with self.assertRaises(ValueError):
                    oci["combine"]({"amd64": parts["amd64"]})
                with self.assertRaises(ValueError):
                    oci["combine"](dict.fromkeys(oci["ARCHES"], parts["amd64"]))

    def test_checked_oras_pull_selects_the_approved_index_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for cpu in oci["ARCHES"]:
                for target in oci["TARGETS"]:
                    make_layout(base / cpu / target, cpu)
            oci["assemble"](base, base / "joined")
            layout = base / "joined/controller"
            path = layout / "index.json"
            root, = json.loads(path.read_bytes())["manifests"]
            blob = lambda d: layout / "blobs/sha256" / d["digest"][7:]
            children = json.loads(blob(root).read_bytes())["manifests"]
            ref = "org.opencontainers.image.ref.name"
            tag = dict(root, annotations={ref: "checked"})
            # ORAS writes a local ref plus the two runtimes and their proof manifests.
            def write(items):
                path.write_bytes(oci["encode"](dict(schemaVersion=2, manifests=items)))

            def check(cpu="amd64", expected=root["digest"]):
                return oci["inspect"](layout, cpu, joined=True, expected=expected, pulled=True)

            for entries in ([tag], [*reversed(children), tag]):
                write(entries)
                for cpu in oci["ARCHES"]:
                    self.assertEqual(check(cpu), oci["inspect"](base / cpu / "controller", cpu))
            with self.assertRaises(ValueError):
                oci["inspect"](layout, "amd64", joined=True, expected=root["digest"])
            for digest in (None, children[0]["digest"], "sha256:" + "0" * 64):
                with self.assertRaises(ValueError):
                    check(expected=digest)
            for invalid in ([root], children, [tag, tag], [tag, root], [tag, *children[:-1]],
                            [tag, *children, children[0]], [tag, *children, dict(tag, annotations={ref: "other"})],
                            [tag, *children[1:], dict(children[0], size=0)],
                            [dict(tag, annotations={ref: "other"}), dict(children[0], annotations={ref: "checked"})]):
                write(invalid)
                with self.assertRaises(ValueError):
                    check()
            write([tag, *children])
            for d in children:
                cpu = d.get("platform", {}).get("architecture")
                if not cpu:
                    cpu, = [c["platform"]["architecture"] for c in children
                            if c["digest"] == d["annotations"]["vnd.docker.reference.digest"]]
                original = blob(d).read_bytes()
                blob(d).write_bytes(b"{}")
                with self.assertRaisesRegex(ValueError, "blob mismatch"):
                    check(cpu)
                blob(d).write_bytes(original)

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
