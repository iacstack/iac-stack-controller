#!/usr/bin/env python3
"""Offline safety checks for the release bundle and its manual promotion."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / ".github/ci/release-bundle.sh"
TARGETS = ("chart", "controller", "runner-opentofu", "runner-terraform")


def digest(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(shutil.which("jq") and shutil.which("git"), "requires jq and Git")
class ReleaseBundleTest(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.tree = subprocess.check_output(
            ["git", "mktree"], cwd=self.root, input="", text=True
        ).strip()
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--allow-empty", "-m", "test"], cwd=self.root, check=True,
                       stdout=subprocess.DEVNULL)
        (self.root / "CHANGELOG.md").write_text("## v0.1.0-alpha.4 — Test\n")
        self.version = "v0.1.0-alpha.4"
        self.chart = self.bundle / "iacstack-controller-0.1.0-alpha.4.tgz"
        self.chart.write_bytes(b"mock helm archive")
        self.source = "a" * 40
        digests = {}
        for target in TARGETS:
            path = self.bundle / target
            blobs = path / "blobs" / "sha256"
            blobs.mkdir(parents=True)
            layers = []
            if target == "chart":
                layers = [{"mediaType": "application/vnd.cncf.helm.chart.content.v1.tar+gzip",
                           "digest": "sha256:" + digest(self.chart.read_bytes())}]
            data = json.dumps({"schemaVersion": 2, "testTarget": target, "layers": layers}).encode()
            key = digest(data)
            (blobs / key).write_bytes(data)
            digests[target] = "sha256:" + key
            (path / "index.json").write_text(json.dumps({"manifests": [{"digest": digests[target]}]}))
        self.manifest = self.bundle / "manifest.json"
        self.manifest.write_text(json.dumps({"version": self.version, "source_sha": self.source,
                                             "source_tree": self.tree, "digests": digests,
                                             "chart_archive_sha256": digest(self.chart.read_bytes())}))
        self.env = dict(os.environ, BUNDLE=str(self.bundle), VERSION=self.version, GITHUB_SHA="b" * 40,
                        GITHUB_REPOSITORY_OWNER="iacstack", GITHUB_REPOSITORY="iacstack/iac-stack-controller",
                        GITHUB_SERVER_URL="https://github.com", GITHUB_ACTOR="maintainer", GH_TOKEN="not-a-token",
                        EVIDENCE_RUN_ID="123", ACCEPTED_MANIFEST_SHA256=digest(self.manifest.read_bytes()),
                        ACCEPTANCE_URL="https://github.com/iacstack/iac-stack-controller/issues/1",
                        RUNNER_TEMP=str(self.root), PROMOTION=str(self.root / "promotion.json"),
                        MOCK_SOURCE=self.source, MOCK_TREE=self.tree, MOCK_KIND_SHA="b" * 40,
                        PATH=f"{self.root}:{os.environ['PATH']}", PREVIEW_ID="rc.1", PREVIEW_RUN_ID="456",
                        PREVIEW_RECEIPT=str(self.root / "release-preview.json"),
                        GITHUB_STEP_SUMMARY=str(self.root / "summary.md"))
        self.mock("gh", """#!/usr/bin/env python3
import json, os, sys, shutil
from pathlib import Path
args = sys.argv[1:]
if args[:2] == ["run", "download"]:
    if "release-preview" in args:
        shutil.copy(os.environ["PREVIEW_RECEIPT"], Path(args[-1]) / "release-preview.json")
elif "/git/commits/" in " ".join(args):
    print(os.environ["MOCK_TREE"])
elif "/jobs?" in " ".join(args):
    if os.environ.get("MOCK_KIND"):
        jobs = [{"name": f"Kind / {e} / {g}", "conclusion": "success"}
                for e in ("tofu", "terraform")
                for g in ("governance", "independent", "lifecycle", "recovery", "active-execution", "adoption")]
        if os.environ.get("INCOMPLETE"):
            jobs.pop()
    elif "/456/jobs?" in " ".join(args):
        jobs = [{"name": "Publish OCI preview to staging", "conclusion": "success"}]
    else:
        jobs = [{"name": "Package unpublished OCI bundle", "conclusion": "success"}]
    print(json.dumps([{"jobs": jobs}]))
elif "/actions/runs/" in " ".join(args):
    kind = os.environ.get("MOCK_KIND")
    workflow = "iacstack-kind-e2e" if kind else "release-candidate"
    sha = os.environ["MOCK_KIND_SHA" if kind else "MOCK_SOURCE"]
    print(json.dumps({"event": "workflow_dispatch", "conclusion": "success",
                      "head_branch": "main" if args[-1].endswith("/456") else "test/release-homologation",
                      "head_repository": {"full_name": os.environ["GITHUB_REPOSITORY"]},
                      "path": f".github/workflows/{workflow}.yml", "head_sha": sha}))
else:
    sys.exit(2)
""")
        self.mock("oras", """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
p = Path(os.environ["RUNNER_TEMP"]) / "registry.json"
state = json.loads(p.read_text()) if p.exists() else {}
if args[0] == "login":
    sys.stdin.read()
elif args[0] == "cp":
    state[args[-1]] = args[-2].split("@")[-1]
    p.write_text(json.dumps(state))
elif args[:2] == ["manifest", "fetch"]:
    if os.environ.get("TAG_COLLISION") and "/preview/" not in args[-1]:
        print(json.dumps({"digest": "sha256:" + "0"*64}))
    elif args[-1] in state:
        print(json.dumps({"digest": state[args[-1]]}))
    else:
        print("MANIFEST_UNKNOWN", file=sys.stderr)
        sys.exit(1)
else:
    sys.exit(2)
""")

    def mock(self, name, source):
        path = self.root / name
        path.write_text(source)
        path.chmod(0o755)

    def invoke(self, action, **env):
        return subprocess.run(["bash", str(SCRIPT), action], capture_output=True, text=True,
                              cwd=self.root, env=self.env | env)

    def test_check_and_promote_without_rebuild(self):
        result = self.invoke("preview")
        self.assertEqual(result.returncode, 0, result.stderr)
        preview_refs = json.loads((self.root / "registry.json").read_text())
        self.assertEqual(len(preview_refs), 4)
        self.assertTrue(all("/preview/0.1.0-alpha.4/rc.1/" in name for name in preview_refs))
        result = self.invoke("promote")
        self.assertEqual(result.returncode, 0, result.stderr)
        published = json.loads((self.root / "registry.json").read_text())
        self.assertEqual(set(published.values()), set(json.loads(self.manifest.read_text())["digests"].values()))
        self.assertEqual(self.invoke("promote").returncode, 0)  # safe retry
        self.assertEqual(self.invoke("check").returncode, 0)

    def test_reject_drift_or_existing_other_tag(self):
        self.assertEqual(self.invoke("preview").returncode, 0)
        for overrides in ({"MOCK_TREE": "d" * 40}, {"TAG_COLLISION": "1"},
                          {"ACCEPTED_MANIFEST_SHA256": "e" * 64}):
            self.assertNotEqual(self.invoke("promote", **overrides).returncode, 0)
            self.assertTrue(all("/preview/" in name for name in json.loads(
                (self.root / "registry.json").read_text())))

    def test_requires_preview_evidence_and_exact_attempt(self):
        self.assertNotEqual(self.invoke("preview", PREVIEW_ID="latest").returncode, 0)
        self.assertNotEqual(self.invoke("promote", PREVIEW_RUN_ID="").returncode, 0)
        self.assertFalse((self.root / "registry.json").exists())
        self.assertEqual(self.invoke("preview").returncode, 0)
        state = self.root / "registry.json"
        registry = json.loads(state.read_text())
        registry[next(iter(registry))] = "sha256:" + "0" * 64
        state.write_text(json.dumps(registry))
        self.assertNotEqual(self.invoke("promote").returncode, 0)
        self.assertTrue(all("/preview/" in name for name in json.loads(state.read_text())))

    def test_detect_chart_bytes_changed(self):
        self.chart.write_bytes(b"different archive")
        self.assertNotEqual(self.invoke("check").returncode, 0)

    def test_require_kind_matrix_and_exact_sha(self):
        result = self.invoke("verify-kind", MOCK_KIND="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.invoke("verify-kind", MOCK_KIND="1", INCOMPLETE="1").returncode, 0)
        self.assertNotEqual(self.invoke("verify-kind", MOCK_KIND="1", MOCK_KIND_SHA="f" * 40).returncode, 0)


if __name__ == "__main__":
    unittest.main()
