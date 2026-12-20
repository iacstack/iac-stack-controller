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
                        KIND_PROFILE="full",
                        GITHUB_REPOSITORY_OWNER="iacstack", GITHUB_REPOSITORY="iacstack/iac-stack-controller",
                        GITHUB_SERVER_URL="https://github.com", GITHUB_ACTOR="maintainer", GH_TOKEN="not-a-token",
                        EVIDENCE_RUN_ID="123", ACCEPTED_MANIFEST_SHA256=digest(self.manifest.read_bytes()),
                        ACCEPTANCE_URL="https://github.com/iacstack/iac-stack-controller/issues/1",
                        RUNNER_TEMP=str(self.root), PROMOTION=str(self.root / "promotion.json"),
                        MOCK_SOURCE=self.source, MOCK_TREE=self.tree, MOCK_KIND_SHA="b" * 40,
                        PATH=f"{self.root}:{os.environ['PATH']}")
        self.mock("gh", """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[:2] == ["run", "download"]:
    pass  # Fixture files are already present.
elif "/git/commits/" in " ".join(args):
    print(os.environ["MOCK_TREE"])
elif "/actions/workflows/" in " ".join(args):
    result = {"id": 123, "head_sha": os.environ["MOCK_KIND_SHA"],
              "head_branch": "test/release-homologation",
              "event": "workflow_dispatch", "conclusion": "success"}
    print(json.dumps([{"workflow_runs": [] if os.environ.get("MISSING_RUN") else [result]}]))
elif "/jobs?" in " ".join(args):
    if os.environ.get("MOCK_KIND"):
        jobs = [{"name": f"Kind / {e} / {g}", "conclusion": "success"}
                for e in ("tofu", "terraform")
                for g in ("governance", "independent", "lifecycle", "recovery", "active-execution", "adoption")]
        if os.environ.get("FOCUSED"):
            jobs = [{"name": "Kind / terraform / v0.4.0-operational-contract",
                     "conclusion": os.environ.get("FOCUSED_RESULT", "success")},
                    {"name": "Regression gate", "conclusion": os.environ.get("GATE_RESULT", "success")}]
        if os.environ.get("INCOMPLETE"):
            jobs.pop()
    else:
        jobs = [{"name": "Package unpublished OCI bundle", "conclusion": "success"}]
    print(json.dumps([{"jobs": jobs}]))
elif "/actions/runs/" in " ".join(args):
    kind = os.environ.get("MOCK_KIND")
    workflow = "iacstack-kind-e2e" if kind else "release-candidate"
    sha = os.environ["MOCK_KIND_SHA" if kind else "MOCK_SOURCE"]
    print(json.dumps({"event": "workflow_dispatch", "conclusion": "success",
                      "head_branch": os.environ.get("MOCK_BRANCH", "test/release-homologation"),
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
    if os.environ.get("TAG_COLLISION"):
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
        result = self.invoke("promote")
        self.assertEqual(result.returncode, 0, result.stderr)
        published = json.loads((self.root / "registry.json").read_text())
        self.assertEqual(set(published.values()), set(json.loads(self.manifest.read_text())["digests"].values()))
        self.assertEqual(self.invoke("promote").returncode, 0)  # safe retry
        self.assertEqual(self.invoke("check").returncode, 0)

    def test_reject_drift_or_existing_other_tag(self):
        for overrides in ({"MOCK_TREE": "d" * 40}, {"TAG_COLLISION": "1"},
                          {"ACCEPTED_MANIFEST_SHA256": "e" * 64}):
            self.assertNotEqual(self.invoke("promote", **overrides).returncode, 0)
            self.assertFalse((self.root / "registry.json").exists())

    def test_detect_chart_bytes_changed(self):
        self.chart.write_bytes(b"different archive")
        self.assertNotEqual(self.invoke("check").returncode, 0)

    def test_require_kind_matrix_and_exact_sha(self):
        result = self.invoke("verify-kind", MOCK_KIND="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.invoke("verify-kind", MOCK_KIND="1", INCOMPLETE="1").returncode, 0)
        self.assertNotEqual(self.invoke("verify-kind", MOCK_KIND="1", MOCK_KIND_SHA="f" * 40).returncode, 0)

    def test_focused_v040_requires_explicit_version_bound_exact_evidence(self):
        exact = {"MOCK_KIND": "1", "FOCUSED": "1", "KIND_PROFILE": "terraform-v040", "VERSION": "v0.4.0"}
        result = self.invoke("verify-kind", **exact)
        self.assertEqual(result.returncode, 0, result.stderr)
        for overrides in (
            {"VERSION": "v0.4.1"},
            {"KIND_PROFILE": "full"},
            {"KIND_PROFILE": "unknown"},
            {"MOCK_KIND_SHA": "f" * 40},
            {"MOCK_BRANCH": "test/another-branch"},
            {"FOCUSED_RESULT": "failure"},
            {"GATE_RESULT": "skipped"},
            {"INCOMPLETE": "1"},
            {"FOCUSED": ""},
        ):
            with self.subTest(overrides=overrides):
                self.assertNotEqual(self.invoke("verify-kind", **(exact | overrides)).returncode, 0)

    def test_promotion_pr_reuses_only_exact_scoped_evidence(self):
        self.mock("git", """#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args[0] == "diff":
    print(os.environ.get("MOCK_DIFF", "internal/cli/status.go" + chr(10) + "website/i18n/en.yaml" + chr(10) + "website/i18n/pt-br.yaml"))
else:
    print({"HEAD": os.environ["GITHUB_SHA"],
           "HEAD^1": os.environ["PR_BASE_SHA"],
           "HEAD^2": os.environ["PR_HEAD_SHA"],
           "HEAD^{tree}": os.environ.get("MERGE_TREE", "d" * 40),
           os.environ["PR_HEAD_SHA"] + "^{tree}": "d" * 40}[args[1]])
""")
        changelog = self.root / "CHANGELOG.md"
        changelog.write_text("## v0.4.0 — Operational contract\n")
        exact = {
            "MOCK_KIND": "1", "FOCUSED": "1", "GITHUB_EVENT_NAME": "pull_request",
            "PR_HEAD_REPOSITORY": "iacstack/iac-stack-controller",
            "PR_HEAD_BRANCH": "test/release-homologation", "PR_BASE_BRANCH": "main",
            "PR_BASE_SHA": "c89d8d3dbc939f7a26eacf1542475d0435365572",
            "PR_HEAD_SHA": "b" * 40, "GITHUB_SHA": "c" * 40,
        }

        def verify(**overrides):
            return subprocess.run(["bash", str(SCRIPT.with_name("release-pr-kind.sh"))],
                                  capture_output=True, text=True, cwd=self.root,
                                  env=self.env | exact | overrides)

        result = verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        docs_assets = (
            "website/layouts/_partials/navbar-lang-selector.html",
            "website/layouts/_partials/sidebar-tree.html",
            "website/layouts/_shortcodes/quickstart-command.html",
            "website/static/examples/consumer/workflow.yaml",
            "website/static/examples/kind-lab/manual-workflow.yaml",
            "website/static/examples/eks-lab/workflows/steps/direct.yaml",
            "website/static/examples/eks-lab/workflows/steps/manual.yaml",
            "website/static/examples/eks-lab/workflows/steps/opa.yaml",
        )
        result = verify(MOCK_DIFF="\n".join(docs_assets))
        self.assertEqual(result.returncode, 0, result.stderr)
        for overrides in (
            {"PR_HEAD_REPOSITORY": "fork/iac-stack-controller"},
            {"PR_HEAD_BRANCH": "test/other"}, {"PR_BASE_BRANCH": "dev"},
            {"PR_BASE_SHA": "0" * 40}, {"MERGE_TREE": "0" * 40},
            {"MOCK_DIFF": "internal/controller/reconciler.go"},
            {"MOCK_DIFF": "website/i18n/other.yaml"},
            {"MOCK_DIFF": "website/static/examples/eks-lab/workflows/other.yaml"},
            {"MOCK_DIFF": "website/layouts/_partials/unrelated.html"},
            {"MOCK_KIND_SHA": "0" * 40}, {"GATE_RESULT": "failed"},
            {"MISSING_RUN": "1"},
        ):
            with self.subTest(overrides=overrides):
                self.assertNotEqual(verify(**overrides).returncode, 0)
        changelog.write_text("## v0.4.1 — Wrong release\n")
        self.assertNotEqual(verify().returncode, 0)


if __name__ == "__main__":
    unittest.main()
