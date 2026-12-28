# SPDX-License-Identifier: Apache-2.0
"""Synthetic files only. Run with python3 -B tests/release/test_hosted_channels.py."""
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("channels", ROOT / ".github/ci/hosted-channels.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
cli = c.cli
STABLE = "v1.2.3"
RC = STABLE + "-rc.1"
SHA = "1" * 40


def put(folder, data):
    raw = data if isinstance(data, bytes) else c.native["encode"](data)
    return dict(digest=c.source["put_blob"](folder, raw), size=len(raw))


def index(folder, data):
    root = put(folder, data)
    (folder / "index.json").write_text(json.dumps(dict(manifests=[root])))
    return root["digest"]


def images(folder, base, bad=False):
    parts = {}
    for arch in c.ARCHES:
        config = put(folder, dict(os="linux", architecture=arch, config=dict(Labels={
            "org.opencontainers.image.revision": SHA, "org.opencontainers.image.version": base})))
        layer = put(folder, dict(test=folder.name, arch=arch))
        image = put(folder, dict(config=config, layers=[layer]))
        image["platform"] = dict(os="linux", architecture=arch)
        layers = []
        for kind, payload in [
            ("https://spdx.dev/Document", dict(spdxVersion="SPDX-2.3", packages=[{"name": "fixture"}])),
            ("https://slsa.dev/provenance/v1", dict(buildDefinition={"test": 1}, runDetails={"test": 1})),
        ]:
            subject = "0" * 64 if bad and arch == "arm64" else image["digest"][7:]
            proof = put(folder, dict(predicateType=kind, predicate=payload, subject=[dict(digest={"sha256": subject})]))
            layers.append(dict(proof, mediaType="application/vnd.in-toto+json"))
        attestation = put(folder, dict(config=put(folder, {}), layers=layers))
        attestation["annotations"] = {"vnd.docker.reference.type": "attestation-manifest",
                                      "vnd.docker.reference.digest": image["digest"]}
        parts[arch] = [image, attestation]
    return index(folder, c.native["combine"](parts))


def plugins(bundle, scope):
    out = bundle / "kubectl-plugin"
    out.mkdir()
    for target in cli.SUPPORTED:
        system, arch = target.split("/")
        folder = bundle / "fixture" / target
        for name in cli.REQUIRED_NOTICES:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text("synthetic notice")
        binary = folder / cli.executable(system)
        binary.write_bytes(target.encode())
        (folder / "provenance.json").write_text(json.dumps(dict(version=scope["version"], platform=target,
            source=SHA, tree=scope["candidateTree"], binarySHA256=cli.checksum(binary), run="42", attempt="1")))
        (folder / "go-build.txt").write_text(
            "\tpath\tgithub.com/iacstack/iac-stack-controller/cmd/iacstack\n"
            f"\tbuild\tGOOS={system}\n\tbuild\tGOARCH={arch}\n\tbuild\tCGO_ENABLED=0\n")
        cli.write_archive(folder, out / cli.filename(scope["version"], target))
    hashes = {p.name: cli.checksum(p) for p in out.glob("*.zip")}
    (out / cli.KREW).write_bytes(cli.manifest_bytes(scope, hashes))
    hashes[cli.KREW] = cli.checksum(out / cli.KREW)
    (out / cli.CHECKSUMS).write_bytes(cli.checksum_list(hashes))


def package(bundle, version, reuse=None):
    bundle.mkdir()
    scope = dict(version=version, candidateSHA=SHA, candidateTree="2" * 40, cliPlatforms=sorted(cli.SUPPORTED))
    plugins(bundle, scope)
    archive = bundle / "fixture_source.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, value in (("SOURCE_REVISION", SHA), ("SOURCE_VERSION", version)):
            entry = tarfile.TarInfo("source/" + name)
            entry.size = len(value)
            tar.addfile(entry, io.BytesIO(value.encode()))
    c.source["create"](bundle, archive.name, SHA, scope["candidateTree"], version)
    manifest = json.loads((bundle / "source-manifest.json").read_bytes())
    manifest["digests"] = {}
    for name in c.IMAGES:
        if reuse:
            shutil.copytree(reuse / name, bundle / name)
            digest = json.loads((bundle / name / "index.json").read_bytes())["manifests"][0]["digest"]
        else:
            digest = images(bundle / name, c.channel(version)[0])
        manifest["digests"][name] = digest
    subprocess.run(["helm", "package", ROOT / "charts/iacstack-controller", "--version", version[1:],
                    "--app-version", version, "--destination", bundle], check=True, stdout=subprocess.PIPE)
    chart = bundle / f"iacstack-controller-{version[1:]}.tgz"
    chart_dir = bundle / "chart"
    layer = put(chart_dir, chart.read_bytes())
    layer["mediaType"] = "application/vnd.cncf.helm.chart.content.v1.tar+gzip"
    manifest["digests"]["chart"] = index(chart_dir, dict(layers=[layer]))
    manifest["chart_archive_sha256"] = cli.checksum(chart)
    (bundle / "manifest.json").write_text(json.dumps(manifest))
    return scope


def simulation(packet, prior=None):
    version = packet["version"]
    previous = c.fingerprint(prior) if prior else None
    checks = {key: c.fingerprint([key, version]) for key in c.CHECKS}
    review = dict(channel=packet["channel"], checks=checks, previous=previous, approved=True,
                  packet=c.fingerprint(dict(distribution=packet, checks=checks, previous=previous)))
    names = ["refs/tags/" + version, c.ROOT + "iacstack-controller:source-" + version,
             c.ROOT + "charts/iacstack-controller:" + version[1:]]
    names.extend(c.ROOT + "iacstack-" + name + ":" + version for name in c.IMAGES)
    names.extend(version + "/" + name for name in packet["assets"])
    producers = {arch: dict(scope=packet["scope"], run=42, attempt=1, platform="linux/" + arch,
                            revision=SHA, tree="2" * 40,
                            manifests={k: packet["platforms"][k][arch] for k in c.IMAGES})
                 for arch in c.ARCHES}
    return review, dict.fromkeys(names), producers


def observed(plan):
    return dict(refs=dict([plan["source"], *plan["copies"]]), assets=plan["assets"],
                gitTag=plan["gitTag"], revision=SHA, prerelease=plan["prerelease"])


class Channels(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_stable_direct(self):
        bundle = self.root / "direct"
        scope = package(bundle, "v0.8.6")
        (bundle / "private-report").write_text("never export")
        packet = c.inspect(bundle, scope, 42, 1)
        review, existing, producers = simulation(packet)
        plan = c.plan(packet, review, existing, producers)
        self.assertFalse(plan["prerelease"])
        self.assertEqual(plan["makeLatest"], "false")
        self.assertEqual(c.finalize(plan, observed(plan))["make_latest"], "true")
        with self.assertRaises(ValueError):
            c.finalize(plan, dict(observed(plan), assets={}))
        for change in (dict(attempt=2), dict(platform="linux/amd64"), dict(manifests={}), dict(run=99)):
            with self.assertRaises(ValueError):
                c.plan(packet, review, existing, dict(producers, arm64=dict(producers["arm64"], **change)))
        self.assertEqual(plan["gitTag"], "v0.8.6")
        self.assertEqual(len(plan["assets"]), 8)
        self.assertNotIn("private-report", json.dumps(plan))
        self.assertEqual(plan["reuse"], {})
        self.assertEqual(plan["source"][0], "ghcr.io/iacstack/iacstack-controller:source-v0.8.6")
        self.assertEqual(len(plan["copies"]), 5)
        with self.assertRaises(ValueError):
            c.inspect(bundle, scope, 42, 2)
        for key in existing:
            with self.assertRaises(ValueError):
                c.plan(packet, review, {**existing, key: "conflict"}, producers)
        with self.assertRaises(ValueError):
            c.plan(packet, review, {}, producers)
        for key in c.CHECKS:
            checks = {k: v for k, v in review["checks"].items() if k != key}
            with self.assertRaises(ValueError):
                c.plan(packet, dict(review, checks=checks), existing, producers)
        with self.assertRaises(ValueError):
            c.plan(packet, dict(review, approved=False), existing, producers)
        with self.assertRaises(ValueError):
            c.plan(dict(packet, attempt=2), review, existing, producers)
        (bundle / "kubectl-plugin/extra.log").touch()
        with self.assertRaises(ValueError):
            c.inspect(bundle, scope, 42, 1)

    def test_future_channels(self):
        first, second = self.root / "rc", self.root / "final"
        rc = c.inspect(first, package(first, RC), 42, 1)
        stable = c.inspect(second, package(second, STABLE, first), 42, 1)
        preview = c.plan(rc, *simulation(rc))
        self.assertTrue(preview["prerelease"])
        self.assertEqual(preview["makeLatest"], "false")
        self.assertEqual(preview["gitTag"], RC)
        self.assertEqual(c.finalize(preview, observed(preview))["make_latest"], "false")
        with self.assertRaises(ValueError):
            c.finalize(preview, dict(observed(preview), prerelease=False))
        self.assertTrue(all(ref.endswith("-rc.1") for ref, _ in preview["copies"]))
        self.assertEqual(preview["copies"][-1][0], c.ROOT + "charts/iacstack-controller:1.2.3-rc.1")
        for folder, version in ((first, RC), (second, STABLE)):
            chart = folder / f"iacstack-controller-{version[1:]}.tgz"
            rendered = subprocess.check_output(["helm", "template", "fixture", chart], text=True)
            self.assertIn("ghcr.io/iacstack/iacstack-controller:" + version, rendered)
            krew = json.loads((folder / "kubectl-plugin" / cli.KREW).read_bytes())
            for row in krew["spec"]["platforms"]:
                self.assertIn("/download/" + version + "/", row["uri"])
                self.assertEqual(row["sha256"], cli.checksum(folder / "kubectl-plugin" / row["uri"].split("/")[-1]))
        with self.assertRaises(ValueError):
            c.plan(stable, *simulation(rc))
        final = c.plan(stable, *simulation(stable, rc), previous=rc)
        self.assertEqual(len(final["reuse"]), 4)
        for name in c.IMAGES:
            self.assertTrue(final["reuse"][name].endswith("@" + rc["digests"][name]))
        with self.assertRaises(ValueError):
            c.promotion(rc, dict(stable, digests=dict(stable["digests"], controller="different")))
        with self.assertRaises(ValueError):
            c.promotion(rc, dict(stable, digests=rc["digests"]))

    def test_bad_subject_and_bytes(self):
        bundle = self.root / "bad"
        scope = package(bundle, STABLE)
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        manifest["digests"]["controller"] = images(bundle / "controller", STABLE, bad=True)
        (bundle / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaises(ValueError):
            c.inspect(bundle, scope, 42, 1)
        manifest["digests"]["controller"] = images(bundle / "controller", STABLE)
        (bundle / "manifest.json").write_text(json.dumps(manifest))
        c.inspect(bundle, scope, 42, 1)
        for path in (bundle / "fixture_source.tar.gz", bundle / "iacstack-controller-1.2.3.tgz",
                     next((bundle / "kubectl-plugin").glob("*.zip"))):
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with self.assertRaises(ValueError):
                c.inspect(bundle, scope, 42, 1)
            path.write_bytes(original)

    def test_versions(self):
        for invalid in ("latest", "1.2.3", "v01.2.3", "v1.2.3+build", STABLE + "-rc.0",
                        STABLE + "-rc.01", STABLE + "-RC.1", STABLE + "-rc.1\n"):
            with self.assertRaises(ValueError):
                c.channel(invalid)


if __name__ == "__main__":
    unittest.main()
