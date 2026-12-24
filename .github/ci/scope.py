#!/usr/bin/env python3
"""Route CI by changed files, with conservative fallback for unknown paths."""
import argparse
import json
import os
import subprocess
import urllib.request
import re
import sys

KEYS = ("go", "contract", "helm", "docs", "smoke", "images", "security", "workflow")
KIND_WORKFLOW = ".github/workflows/iacstack-kind-e2e.yml"
CONTROL = {".github/ci/release-gate.py", ".github/ci/scope.py",
               ".github/ci/reviewed-release.py", ".github/workflows/promote-reviewed.yml",
               "tests/release/test_reviewed_release.py",
               ".github/workflows/release-process-validation.yml", "tests/release/test_release_gate.py",
               "docs/release-normal.md", "RELEASE_PROCESS.md", "AGENTS.md"}


def verified_release_pr(event, git, request):
    """Reuse the exact completed regression for an unchanged G1 release PR."""
    pr = event.get("pull_request", {})
    repo = "iacstack/iac-stack-controller"
    if (pr.get("base", {}).get("ref") != "main"
            or pr["head"]["ref"] != "test/release-homologation"
            or any(pr[k]["repo"]["full_name"] != repo for k in ("base", "head"))):
        return None
    head, base = pr["head"]["sha"], pr["base"]["sha"]
    if not all(re.fullmatch("[0-9a-f]{40}", r) for r in (head, base)):
        return None
    for path in git("ls-tree", "-r", "--name-only", base, "licensing/release-scopes").splitlines():
        if not re.fullmatch(r"licensing/release-scopes/v\d+\.\d+\.\d+\.json", path):
            continue
        scope = json.loads(git("show", base + ":" + path))
        if not (scope.get("gate") == "G1" and scope.get("status") == "approved"
                and scope.get("candidateSHA") == head
                and scope["candidateTree"] == git("rev-parse", head + "^{tree}")):
            continue
        # Never reuse when base changed the tested product or its test harness.
        for name in git("diff", "--name-only", "--no-renames", "-z", head, "HEAD").split("\0"):
            if name and name != path and name not in CONTROL:
                raise ValueError("Additional input on top of qualified source: " + name)
        expected = {"Kind / " + tool + " / " + group for tool in ("terraform", "tofu")
                    for group in ("governance", "independent", "lifecycle", "recovery", "active-execution", "adoption")}
        runs = request("actions/workflows/iacstack-kind-e2e.yml/runs?event=workflow_dispatch&head_sha=" + head)
        for run in runs["workflow_runs"]:
            if (run["head_sha"] == head and run["head_branch"] == pr["head"]["ref"]
                    and run["head_repository"]["full_name"] == repo and run["conclusion"] == "success"
                    and run["path"] == KIND_WORKFLOW and run["event"] == "workflow_dispatch"):
                jobs = request("actions/runs/" + str(run["id"]) + "/jobs?per_page=100")
                actual = [j for j in jobs["jobs"] if j["name"].startswith("Kind / ")]
                if (len(actual) == len(expected) and {j["name"] for j in actual} == expected
                        and all(j["conclusion"] == "success" for j in actual)):
                    return run["id"]
        raise ValueError("Cannot prove all qualified Kind jobs for the G1 release PR")
    return None


def release_evidence():
    if os.getenv("GITHUB_EVENT_NAME") != "pull_request":
        return None
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()
    def request(endpoint):
        url = "https://api.github.com/repos/iacstack/iac-stack-controller/" + endpoint
        with urllib.request.urlopen(url, timeout=30) as response:
            return json.load(response)
    with open(os.environ["GITHUB_EVENT_PATH"]) as event:
        return verified_release_pr(json.load(event), git, request)


def classify(paths, full=False):
    result = dict.fromkeys(KEYS, bool(full))
    def mark(*names):
        for name in names:
            result[name] = True
    for path in paths:
        if path.startswith(".github/workflows/") or path.startswith(".github/ci/"):
            mark("go", "contract", "helm", "docs", "smoke", "images", "security", "workflow")
        elif path.startswith(".github/security/"):
            mark("security", "images", "workflow")
        elif path.endswith(("/README.md", "/README.pt-br.md")) and not path.startswith("website/"):
            pass
        elif path.startswith(("api/", "internal/", "cmd/")) or path in ("go.mod", "go.sum"):
            mark("go", "contract", "security", "smoke")
            if path.startswith("api/"):
                mark("helm")
        elif path.startswith("charts/"):
            mark("helm", "contract", "smoke")
        elif path.startswith("config/"):
            mark("contract", "helm", "smoke", "go")
        elif path.startswith("tests/e2e/"):
            mark("contract", "smoke")
        elif path.startswith("tests/contract/"):
            mark("contract")
        elif path.startswith("tests/acceptance/"):
            mark("contract")
        elif path.startswith("website/static/examples/"):
            mark("docs", "contract", "smoke")
        elif path.startswith("website/"):
            mark("docs")
        elif path in ("Dockerfile", ".dockerignore", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md") or path.startswith("LICENSES/"):
            mark("images", "security", "smoke")
        elif path.startswith(("docs/", ".github/ISSUE_TEMPLATE/")) or path.endswith((".md", ".txt")) or path in (".gitignore", ".github/pull_request_template.md"):
            # Editorial and governance changes do not need a Kubernetes cluster.
            pass
        else:
            # Do not silently skip a new runtime/build input.
            mark(*KEYS)
    # Qualification and its receipts consume prior functional runs. A change
    # confined to the release control path has no Kubernetes runtime inputs.
    if ".github/ci/release-gate.py" in paths and not full and all(p in CONTROL or re.fullmatch(
            r"licensing/release-scopes/v[0-9]+\.[0-9]+\.[0-9]+\.json", p) for p in paths):
        result["smoke"] = False
    if paths and not full and all(re.fullmatch(
            r"licensing/artifact-reviews/v\d+\.\d+\.\d+-[a-f0-9]{64}\.json", p) for p in paths):
        result["smoke"] = False
    return result

def kind_profile(paths, *, full=False):
    # Route former standalone PR triggers through the single CI Kind job.
    if full or any(path.startswith("tests/e2e/") or path == KIND_WORKFLOW for path in paths):
        return "full"
    return "smoke"


def self_test():
    cases = [
        (["README.md", "CONTRIBUTING.md"], set()),
        (["website/content/docs/getting-started/helm.md"], {"docs"}),
        (["website/static/examples/quickstart/workflow.yaml"], {"docs", "contract", "smoke"}),
        (["internal/controller/reconciler.go"], {"go", "contract", "security", "smoke"}),
        (["internal/cli/claim.go"], {"go", "contract", "security", "smoke"}),
        (["charts/iacstack-controller/values.yaml"], {"helm", "contract", "smoke"}),
        (["Dockerfile"], {"images", "security", "smoke"}),
        ([".github/workflows/validate.yml"], set(KEYS)),
        (["new-build-input"], set(KEYS)),
    ]
    for paths, expected in cases:
        assert {k for k, v in classify(paths).items() if v} == expected, paths
    release = [".github/ci/release-gate.py", "licensing/release-scopes/v1.2.3.json"]
    assert not classify(release)["smoke"] and classify(release)["security"]
    assert classify(release, full=True)["smoke"]
    for runtime in ("internal/controller/main.go", "Dockerfile", "unknown", KIND_WORKFLOW):
        assert classify(release + [runtime])["smoke"]
    assert all(classify([], full=True).values())
    for paths in (["tests/e2e/run.py"], [KIND_WORKFLOW], ["docs/roadmap.md", "tests/e2e/fixture.yaml"]):
        assert classify(paths)["smoke"] and kind_profile(paths) == "full", paths
    for paths in (["internal/controller/controller.go"], ["website/static/examples/quickstart/stack.yaml"]):
        assert classify(paths)["smoke"] and kind_profile(paths) == "smoke", paths
    for paths in (["README.md"], ["website/content/docs/tutorials/create-workflow.md"]):
        assert not classify(paths)["smoke"], paths
    assert kind_profile([], full=True) == "full"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    paths = [p.decode("utf-8", errors="surrogateescape") for p in sys.stdin.buffer.read().split(b"\0") if p]
    selected = classify(paths, args.full)
    if selected["smoke"] and not args.full:
        reused = release_evidence()
        if reused:
            selected["smoke"] = False
            print("Verified 12 exact Kind jobs from run " + str(reused), file=sys.stderr)
    for key, value in selected.items():
        print(f"{key}={'true' if value else 'false'}")
    print(f"kind_profile={kind_profile(paths, full=args.full)}")

if __name__ == "__main__":
    main()
