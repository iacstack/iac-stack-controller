# SPDX-License-Identifier: Apache-2.0
"""Inert, local-only inputs. No workflow, release or registry permissions."""
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import platform
import subprocess
import tarfile
import unittest
from unittest.mock import patch

import test_release_cycle as cycle
from test_release_gate import fixture as gate_fixture
from test_native_086 import make_layout

ROOT = Path(__file__).resolve().parents[2]
c = runpy.run_path(str(ROOT / "tools/delivery/custody.py"))
encode, sha = c["encode"], c["digest"]
repro = runpy.run_path(str(ROOT / "tools/delivery/reproducible.py"))
H = "1" * 64
V = "v1.2.3"


def blob(folder, data):
    key = sha(data)
    (folder / key).write_bytes(data)
    return dict(size=len(data), digest="sha256:" + key)


class Custody(unittest.TestCase):
    def setUp(self):
        self.prepare(c["CPUS"])
        self.frozen = c["join"](self.parts, self.identity)

    def prepare(self, cpus, live=False):
        f = cycle.PluginDistributionTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        if live:
            f.run_id, f.attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
        if live:
            f.scope["cliPlatforms"] = c["owned"]({"clients": f.scope["cliPlatforms"]}, cpus[0])
        self.assets = f.fixture()
        self.root = f.folder
        self.identity = dict(candidateSHA="a"*40, candidateTree="b"*40, version=V, previousVersion="v0.8.5",
                             controlPlaneSHA="c"*40, run=77, attempt=1, scopeSHA256=H,
                             qualificationSHA256=H, documentationSHA256=H)
        if live:
            self.identity.update(run=int(os.environ["GITHUB_RUN_ID"]), attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
                                 controlPlaneSHA=os.environ["GITHUB_SHA"])
        plan = c["binding"](self.identity)
        subprocess.run(["helm", "package", ROOT / "charts/iacstack-controller", "--version", V[1:],
                        "--app-version", V, "--destination", self.root], check=True, stdout=subprocess.DEVNULL)
        self.parts = {}
        for arch in cpus:
            local = self.root / arch
            local.mkdir(mode=0o700)
            chart = local / "iacstack-controller-1.2.3.tgz"
            repro["chart"](self.root / chart.name, chart)
            (local / "kubectl-plugin").mkdir()
            for target in c["owned"](plan, arch):
                name = f.plugin["filename"](V, target)
                shutil.copyfile(f.bundle / "kubectl-plugin" / name, local / "kubectl-plugin" / name)
            if arch == "amd64":
                with tarfile.open(local / "test_source.tar.gz", "w:gz") as archive:
                    for key, value in (("SOURCE_VERSION", V), ("SOURCE_REVISION", "a"*40)):
                        item = tarfile.TarInfo("source/" + key)
                        item.size = len(value)
                        archive.addfile(item, io.BytesIO(value.encode()))
                c["source"]["create"](local, "test_source.tar.gz", "a"*40, "b"*40, V)
                (local / "upstream.json").write_bytes(encode(dict(fixture=True)))
                layout = local / "chart/blobs/sha256"
                layout.mkdir(parents=True)
                layer = blob(layout, chart.read_bytes())
                layer["mediaType"] = "application/vnd.cncf.helm.chart.content.v1.tar+gzip"
                desc = blob(layout, encode(dict(layers=[layer])))
                (local / "chart/index.json").write_bytes(encode(dict(manifests=[desc])))
            for name in c["IMAGES"]:
                layout = local / name
                with patch.dict(make_layout.__globals__, SHA="a"*40):
                    config = make_layout(layout, arch, version=V)
                # The older fixture omits OCI descriptor fields. Populate them before hashing.
                data = json.loads((layout / "index.json").read_bytes())
                index = config.parent / data["manifests"][0]["digest"][7:]
                doc = json.loads(index.read_bytes())
                for row in doc["manifests"]:
                    row["mediaType"] = "application/vnd.oci.image.manifest.v1+json"
                    row.setdefault("platform", dict(os="unknown", architecture="unknown"))
                data["manifests"] = [blob(config.parent, encode(doc))]
                (layout / "index.json").write_bytes(encode(data))
                record = dict(config="sha256:" + config.name, revision="a"*40, target=name, platform="linux/" + arch)
                (local / (name + "-inventory.json")).write_bytes(encode(record))
                if name == "controller":
                    (local / "scan.json").write_bytes(encode(dict(SchemaVersion=2, Results=[{}],
                                                                 Metadata=dict(ImageID=record["config"]))))
            (local / "reports").mkdir()
            cases = {}
            for case in plan["acceptance"]:
                if (case.startswith(("quickstart/" + arch + "/", "native/" + arch + "/")) or
                        case in {"cli/" + t for t in c["owned"](plan, arch)} or
                        (arch == "amd64" and case.startswith(("install/", "upgrade-rollback/")))):
                    key = sha(case.encode())
                    (local / "reports" / key).write_text(case)
                    cases[case] = dict(reportSHA256=key, status="PASS", cleanupComplete=True)
            (local / "acceptance.json").write_bytes(encode(dict(identity=self.identity, cases=cases)))
            self.parts[arch] = c["measure"](local, arch, self.identity)

    def test_native_bytes_equal_future_indexes(self):
        with patch.dict(os.environ, GITHUB_SHA="a"*40, VERSION=V):
            c["oci"]["assemble"](self.root, self.root / "joined")
        for target in c["IMAGES"]:
            index = json.loads((self.root / "joined" / target / "index.json").read_bytes())
            self.assertEqual(index["manifests"][0]["digest"], self.frozen["digests"][target])
        self.assertNotIn(str(self.root), str(self.frozen))
        self.assertEqual(len(self.frozen["cliAssets"]), 8)
        self.assertEqual(self.frozen["cliAssets"], self.assets)
        self.assertEqual(len(self.parts["amd64"]["cliAssets"]), 5)
        self.assertEqual(len(self.parts["arm64"]["cliAssets"]), 1)

    def test_reject_missing_and_mixed_evidence(self):
        for change in [lambda p: p.pop("arm64"), lambda p: p["arm64"]["identity"].update(attempt=2),
                       lambda p: p["amd64"]["cliAssets"].popitem(),
                       lambda p: p["arm64"]["descriptors"].pop("runner-ansible"),
                       lambda p: p["arm64"].update(chartSHA256=H),
                       lambda p: p["amd64"].update(privateLog="not review metadata"),
                       lambda p: p["amd64"]["descriptors"]["controller"][0].update(path="/tmp/fixture")]:
            parts = {a: deepcopy(part) for a, part in self.parts.items()}
            change(parts)
            with self.assertRaises(ValueError):
                c["join"](parts, self.identity)

    def test_exact_review_then_rehash_both_disks(self):
        packet = dict(self.frozen, manifestSHA256=H, bundleIndexSHA256=H)
        review = gate_fixture()[-1]
        review.update(packet, packet=packet, packetSHA256=sha(encode(packet)), standaloneCLIReviewed=True)
        for arch in c["CPUS"]:
            args = (self.root / arch, arch, self.parts, self.identity, packet)
            proof = c["hold"](*args, lambda _: review)
            self.assertEqual(proof["nativeReceiptSHA256"], self.frozen["nativeReceipts"][arch])
            for change in (dict(packetSHA256=H), dict(documentationReviewed=False),
                           dict(standaloneCLIReviewed=False), dict(unresolved=["fixture"])):
                with self.assertRaises(ValueError):
                    c["hold"](*args, lambda _: dict(review, **change))
            (self.root / arch / "unexpected").write_text("changed")
            with self.assertRaisesRegex(ValueError, "Local payload changed"):
                c["hold"](*args, lambda _: review)

    def test_peer_appears_after_first_read(self):
        import zipfile
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("receipt.json", encode(self.parts["arm64"]))
        raw = data.getvalue()
        item = dict(name="custody-77-1-arm64", expired=False, workflow_run=dict(id=77),
                    size_in_bytes=len(raw), digest="sha256:" + sha(raw), id=123)
        first = dict(total_count=0, artifacts=[])
        second = dict(total_count=1, artifacts=[item])
        partial = dict(total_count=1, artifacts=[])
        pages = iter([first, partial, second])
        requests = []

        def get(endpoint):
            requests.append(endpoint)
            return next(pages)

        with patch("time.sleep"):
            result = c["peer_receipt"]("arm64", self.identity, 77, 1, get, lambda _: raw)
        self.assertEqual(result, self.parts["arm64"])
        self.assertEqual(len(set(requests)), 3)
        with patch("time.sleep") as sleep, self.assertRaisesRegex(ValueError, "Incomplete artifact list"):
            c["peer_receipt"]("arm64", self.identity, 77, 1, lambda _: partial, lambda _: self.fail())
        self.assertEqual(sleep.call_count, 5)
        with self.assertRaisesRegex(ValueError, "Duplicate metadata artifact"):
            c["peer_receipt"]("arm64", self.identity, 77, 1,
                              lambda _: dict(total_count=2, artifacts=[item, item]), lambda _: self.fail())
        with self.assertRaises(ValueError):
            c["peer_receipt"]("arm64", self.identity, 77, 1, lambda _: second, lambda _: raw + b"x")

    def test_no_implicit_approval(self):
        packet = dict(self.frozen, manifestSHA256=H, bundleIndexSHA256=H)
        args = (self.root / "arm64", "arm64", self.parts, self.identity, packet)
        with self.assertRaises(TimeoutError):
            c["hold"](*args, lambda _: None, timeout=1, clock=iter([0, 0, 1, 1]).__next__, sleep=lambda _: None)
        with self.assertRaises(ValueError):
            c["hold"](*args, lambda _: dict(status="approved"))
        (self.root / "arm64/acceptance.json").write_bytes(encode(dict(identity=self.identity, cases={})))
        with self.assertRaises(ValueError):
            c["measure"](self.root / "arm64", "arm64", self.identity)


def hosted_fixture(arch):
    expected = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    if platform.system() != "Linux" or arch != expected:
        raise ValueError("Wrong native runner")
    fixture = Custody()
    try:
        fixture.prepare([arch], live=True)
        before = fixture.parts[arch]
        if c["measure"](fixture.root / arch, arch, fixture.identity) != before:
            raise ValueError("Changed bytes on isolated disk")
        base = Path(os.environ["RUNNER_TEMP"]) / "custody-fixture"
        base.mkdir(mode=0o700)
        shutil.copytree(fixture.root / arch, base / arch)
        c["gate"]["write"](base / "receipt.json", before)
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(arch + "=" + encode(before).decode().strip(), file=out)
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if sys.argv[1:] == ["compare"]:
        parts = {a: json.loads(os.environ[a.upper()]) for a in c["CPUS"]}
        joined = c["join"](parts, parts["amd64"]["identity"])
        print("PASS fixture indexes", sha(encode(joined)), "publication disabled")
    elif sys.argv[1:2] == ["peer"]:
        arch = sys.argv[2]
        base = Path(os.environ["RUNNER_TEMP"]) / "custody-fixture"
        local = c["read"](base / "receipt.json")
        identity = local["identity"]
        other, = set(c["CPUS"]) - {arch}
        # Exercise the same first listing and self-read as the official producer.
        own = c["peer_receipt"](arch, identity, int(os.environ["GITHUB_RUN_ID"]),
                                int(os.environ["GITHUB_RUN_ATTEMPT"]), c["gate"]["gh"], c["gate"]["github_read"])
        if own != local:
            raise ValueError("Own receipt differs")
        peer = c["peer_receipt"](other, identity, int(os.environ["GITHUB_RUN_ID"]),
                                 int(os.environ["GITHUB_RUN_ATTEMPT"]), c["gate"]["gh"], c["gate"]["github_read"])
        result = c["join"]({arch: local, other: peer}, identity)
        if c["measure"](base / arch, arch, identity) != local:
            raise ValueError("Changed fixture during peer exchange")
        print("Verified both receipts while local disk is live", sha(encode(result)))
    elif sys.argv[1:2] == ["measure"]:
        hosted_fixture(sys.argv[2])
    else:
        unittest.main()
