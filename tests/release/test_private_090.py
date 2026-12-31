# SPDX-License-Identifier: Apache-2.0
"""Private route checks using only temporary fixtures, local bytes and stubbed network reads."""
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_release_gate import S, H, fixture, g

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools/delivery")]
import distribution

cycle = runpy.run_path(str(ROOT / ".github/ci/release-cycle.py"))
delivery = cycle["delivery"]
verify = runpy.run_path(str(ROOT / "scripts/verify-upstream-source-artifacts.py"))
V = "v0.9.0"


class PrivateRelease(unittest.TestCase):
    def test_no_coupled_delivery(self):
        for phase in distribution.PHASES:
            with patch.object(distribution, "VERSION", V), patch.object(distribution, "PHASE", phase):
                for action in ("select", "build", "publish"):
                    with self.assertRaisesRegex(ValueError, "private"):
                        distribution.context(action)

    def test_private_preparation_has_no_promotion_job_or_packet(self):
        env = dict(GITHUB_JOB="prepare", GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
                   GITHUB_REPOSITORY=g.REPO, GITHUB_RUN_ATTEMPT="1", GITHUB_REF_PROTECTED="true",
                   GITHUB_SHA=S["candidateSHA"], GITHUB_WORKFLOW_SHA=S["candidateSHA"])
        for phase in cycle["PHASES"]:
            job = dict({"native-stage": "native"}, promote="promote", latest="latest").get(phase, "prepare")
            job_env = dict(env, GITHUB_JOB=job, PACKET=H if job in ("promote", "latest") else "")
            cycle["check_phase"](phase, job_env)
            for change in (dict(PACKET="" if job_env["PACKET"] else H), dict(GITHUB_RUN_ATTEMPT="2"),
                           dict(GITHUB_JOB="publish"), dict(GITHUB_REF_PROTECTED="false")):
                with self.assertRaises(ValueError):
                    cycle["check_phase"](phase, dict(job_env, **change))

    def test_wrong_job_stops_before_reading_credentials_or_writing(self):
        with patch.dict(os.environ, dict(VERSION=V, GITHUB_JOB="prepare", PACKET=H), clear=True), \
             patch.object(sys, "argv", ["cycle", "promote"]), patch.object(subprocess, "run") as run:
            with self.assertRaises(ValueError):
                cycle["main"]()
            run.assert_not_called()

    def test_only_original_kind_matrix_and_fresh_delta(self):
        scope = fixture()[0]
        cases = scope["qualification"][:4]
        for case in cases:
            case.update(branch="dev/v0.9.0", event="push", testedSHA=g.I6, runID=52899772191,
                        runAttempt=1, jobName="kind (history, {engine}, {tool})".format(**case))
        scope.update(version=V, previousVersion="v0.8.7", qualification=cases,
                     platforms=["linux/amd64", "linux/arm64"], cliPlatforms=sorted(g.plugin["SUPPORTED"]),
                     cloudScope=dict(decision="out-of-scope", providerInputsChanged=False, reason="Kind only"))
        g.scope_check(scope, V, S)
        for delta in (dict(runID=123), dict(event="workflow_dispatch"), dict(testedSHA="0"*40)):
            with patch.dict(cases[0], delta), self.assertRaises(ValueError):
                g.scope_check(scope, V, S)
        with self.assertRaisesRegex(ValueError, "independent"):
            g.check_delivery_delta(ROOT, dict(scope, deliveryReview={}), ROOT)

    def test_g2_requires_actual_packet_and_rights(self):
        packet, review = fixture()[-2:]
        packet.update(version=V, packetRunID=25, sourceIndexSHA256=H, sourceArchiveSHA256=H,
                      digests={k: "sha256:" + H for k in g.targets_for(V)}, chartArchiveSHA256=H,
                      cliAssets={"fixture": H}, nativeAcceptance={"fixture": H}, kubectlInventorySHA256=H)
        h = g.digest(g.encode(packet))
        review.update(version=V, packet=packet, packetSHA256=h, humanApproval=True, approvedBy="test fixture",
                      approvedAt="2026-01-01T00:00:00Z", rightsReviewReference="fixture", decisionReference="fixture",
                      artifactRightsApproved=True, kubectlReviewed=True, terraformUseReviewed=True, standaloneCLIReviewed=True)
        g.review_check(review, h, packet)
        for field in ("humanApproval", "artifactRightsApproved", "kubectlReviewed", "terraformUseReviewed",
                      "standaloneCLIReviewed", "decisionReference", "rightsReviewReference", "approvedBy"):
            with self.assertRaises(ValueError):
                g.review_check(dict(review, **{field: False}), h, packet)
        for delta in (dict(packetSHA256=H), dict(packet={}), dict(approvedAt="2999-01-01T00:00:00Z"),
                      dict(approvedAt="2026-01-01"), dict(unresolved=["rights"])):
            with self.assertRaises(ValueError):
                g.review_check(dict(review, **delta), h, packet)

    def test_no_approval_predating_packet(self):
        run = dict(id=123, path=cycle["WORKFLOW"], event="workflow_dispatch", head_branch="main",
                   head_sha=S["candidateSHA"], repository={"full_name": g.REPO}, head_repository={"full_name": g.REPO},
                   run_attempt=1, status="completed", conclusion="success")
        jobs = dict(jobs=[dict(name="Private release / packet", conclusion="success", completed_at="2026-01-01T11:15:00Z")])
        def api(path):
            return jobs if path.endswith("/jobs") else run
        g.packet_producer(123, S["candidateSHA"], "2026-01-01T08:16:00-03:00", api)
        with self.assertRaisesRegex(ValueError, "predates"):
            g.packet_producer(123, S["candidateSHA"], "2026-01-01T08:14:00-03:00", api)

    def test_frozen_bytes_before_first_remote_operation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bundle = folder / "bundle"
            bundle.mkdir()
            source = bundle / "source"
            source.write_bytes(b"approved fixture")
            index = folder / "bundle-index.json"
            g.write(index, dict(schema=1, files=g.inventory(bundle)))
            h = g.sha(index)
            g.check_frozen_index(folder, h)
            args = SimpleNamespace(private=folder, version=V)
            with patch.object(subprocess, "run") as run:
                for change in (lambda: source.write_bytes(b"other"), source.unlink,
                               lambda: (bundle / "unknown").write_bytes(b"extra")):
                    change()
                    with self.assertRaises(ValueError):
                        g.transfer_verified(args, S["candidateSHA"], H, h)
                run.assert_not_called()

    def test_latest_requires_the_reviewed_manifest_and_source_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bundle = folder / "bundle"
            bundle.mkdir()
            manifest = fixture()[1]
            manifest.update(version=V)
            g.write(bundle / "manifest.json", manifest)
            g.write(folder / "bundle-index.json", dict(schema=1, files=g.inventory(bundle)))
            packet = dict(S, bundleIndexSHA256=g.sha(folder / "bundle-index.json"),
                          manifestSHA256=g.sha(bundle / "manifest.json"), digests=manifest["digests"],
                          sourceOCIDigest=manifest["source_oci_digest"], chartArchiveSHA256=H, sourceArchiveSHA256=H)
            g.write(folder / "review-packet.json", packet)
            review = dict(packet=packet, packetSHA256=g.sha(folder / "review-packet.json"))
            head = "4" * 40
            receipt = dict(manifest, accepted_manifest_sha256=packet["manifestSHA256"],
                           packet_sha256=review["packetSHA256"], main_sha=head, corresponding_source={"sha256": H})
            cycle["check_receipt"](folder, receipt, review, head)
            for delta in (dict(main_sha="5"*40), dict(packet_sha256="2"*64), dict(digests={}),
                          dict(corresponding_source={"sha256": "3"*64}), dict(chart_archive_sha256="0"*64)):
                with self.assertRaises(ValueError):
                    cycle["check_receipt"](folder, dict(receipt, **delta), review, head)

    def test_kubectl_per_arch_and_notices(self):
        data = g.read(ROOT / "licensing/native/kubectl.json")
        self.assertEqual(set(data["platforms"]), {"amd64", "arm64"})
        self.assertEqual(len(data["modules"]), 80)
        self.assertEqual(len(data["legalFiles"]), 481)
        self.assertIn("go/src/vendor/golang.org/x/net/LICENSE", data["legalFiles"])
        self.assertTrue(all(row["legalPaths"] for row in data["modules"]))
        self.assertEqual(data["recipeSHA256"], g.sha(ROOT / "scripts/build-kubectl.sh"))
        self.assertEqual(data["toolchain"], "go1.26.12")
        self.assertEqual(len(data["sources"]), 8)
        linked = {row["module"]: row["version"] for row in data["modules"]}
        self.assertEqual(linked["golang.org/x/net"], "v0.64.0")
        self.assertEqual(linked["go.opentelemetry.io/otel/trace"], "v1.47.0")
        self.assertIn("v1.36.8@sha256:", data["upstreamImage"])
        for arch, platform in data["platforms"].items():
            self.assertNotEqual(platform["upstreamSHA256"], platform["binarySHA256"])
            self.assertEqual((ROOT / "Dockerfile").read_text().count(platform["binarySHA256"]), 2)
            values = {"usr/local/bin/kubectl": platform["binarySHA256"],
                      "usr/share/licenses/iacstack/kubectl-NOTICES.txt": data["noticeSHA256"]}
            verify["check_kubectl"](values, arch, ROOT)
            for name in values:
                with self.assertRaises(ValueError):
                    verify["check_kubectl"](dict(values, **{name: H}), arch, ROOT)
            with self.assertRaises(ValueError):
                verify["check_kubectl"](values, "amd64" if arch == "arm64" else "arm64", ROOT)

    def test_public_checks_use_unauthenticated_bytes(self):
        def fetch(url, timeout):
            self.assertEqual(url, "https://github.com/" + g.REPO + "/releases/download/v0.9.0/fixture")
            stream = io.BytesIO(b"public bytes")
            stream.geturl = lambda: url
            return stream
        delivery["anonymous_assets"](V, {"fixture": g.digest(b"public bytes")}, fetch)
        with self.assertRaises(ValueError):
            delivery["anonymous_assets"](V, {"fixture": H}, fetch)

    def test_version_notes_before_first_write(self):
        data = dict(S, digests={}, cliAssets={}, sourceOCIDigest="sha256:" + H, sourceArchiveSHA256=H)
        with patch.dict(os.environ, GITHUB_RUN_ID="123", GITHUB_SHA=S["candidateSHA"]):
            body = delivery["notes"](dict(version=V, packet=data), H)
        self.assertIn("/blob/v0.9.0/docs/platform-090-pt-br.md", body)
        self.assertNotIn("## [v0.8.7]", body)


if __name__ == "__main__":
    unittest.main()
