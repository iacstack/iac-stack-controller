#!/usr/bin/env python3
"""Route CI by changed files, with conservative fallback for unknown paths."""
import argparse
import re
import sys

KEYS = ("go", "contract", "helm", "docs", "smoke", "images", "security", "workflow")
KIND_WORKFLOW = ".github/workflows/iacstack-kind-e2e.yml"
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
    control = {".github/ci/release-gate.py", ".github/ci/scope.py",
               ".github/workflows/release-process-validation.yml", "tests/release/test_release_gate.py",
               "docs/release-normal.md", "RELEASE_PROCESS.md", "AGENTS.md"}
    if ".github/ci/release-gate.py" in paths and not full and all(p in control or re.fullmatch(
            r"licensing/release-scopes/v[0-9]+\.[0-9]+\.[0-9]+\.json", p) for p in paths):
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
    for key, value in classify(paths, args.full).items():
        print(f"{key}={'true' if value else 'false'}")
    print(f"kind_profile={kind_profile(paths, full=args.full)}")

if __name__ == "__main__":
    main()
