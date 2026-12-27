#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""One manual, version-bound hosted distribution of the 0.8 product."""
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
shared = runpy.run_path(str(ROOT / ".github/ci/hosted-distribution.py"))
gate, plugin, run = shared["gate"], shared["plugin"], shared["run"]
need, index = gate["need"], shared["index"]
VERSION = "v0.8.0"
# git ls-tree -z over the tested b2720a2 product, including legal inputs.
PRODUCT = "aabd7304412e32b0899e5e79a331e73004585c10c95e32aa2e273f7f25a66534"
INPUTS = ("Dockerfile .dockerignore go.mod go.sum internal api charts cmd config scripts "
          "licensing LICENSES LICENSE NOTICE THIRD_PARTY_NOTICES.md examples").split()
WORKFLOW = gate["REPO"] + "/.github/workflows/release-080.yml@refs/heads/main"


def context(env, job):
    need(env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
         and env.get("GITHUB_WORKFLOW_REF") == WORKFLOW
         and env.get("GITHUB_REF") == "refs/heads/main"
         and env.get("GITHUB_JOB") == job and env.get("VERSION") == VERSION
         and env.get("GITHUB_REPOSITORY") == gate["REPO"], "Unexpected release context")


def scope():
    snapshot = subprocess.check_output(["git", "ls-tree", "-z", "HEAD", "--", *INPUTS], cwd=ROOT)
    need(gate["digest"](snapshot) == PRODUCT, "Product inputs differ from b2720a2")
    return dict(gate["source_id"](ROOT), version=VERSION, cliPlatforms=sorted(plugin["SUPPORTED"]))


def notes(source, manifest):
    lines = ["## IaC Stack Controller 0.8.0", "",
             "Generate native workflows, review plans with the kubectl plugin and submit typed inputs. "
             "Argo Workflows remains the default. Tekton Pipelines is supported and has its own Quickstarts.", "",
             "Start with [Kind, Kubernetes or EKS](https://iacstack.io/docs/getting-started/) "
             "or [leia em português](https://iacstack.io/pt-br/docs/getting-started/). "
             "Use matching 0.8.0 components. For upgrades from 0.6.0, "
             "[update the seven CRDs in place](https://iacstack.io/docs/operations/helm-lifecycle/) "
             "before updating the controller. Review typed values before rollback.", "",
             "Download the kubectl plugin for your OS and architecture and verify the SHA-256 list. "
             "The attached iacstack.yaml is a local Krew manifest.", "",
             "## Linux amd64 distribution", "",
             "~~~sh", "helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.0",
             "oras pull ghcr.io/iacstack/iacstack-controller@" + manifest["source_oci_digest"], "~~~", "",
             "Source commit " + source["candidateSHA"], "",
             "Source archive SHA-256 " + manifest["source_archive_sha256"], ""]
    for name, digest in sorted(manifest["digests"].items()):
        ref = "charts/iacstack-controller:0.8.0" if name == "chart" else "iacstack-" + name + ":" + VERSION
        lines.append("- ghcr.io/iacstack/" + ref + " · " + digest)
    return "\n".join(lines)


def publish(base, source):
    shared["publish"](base, source, "v0.6.0", notes)


def main(action):
    context(os.environ, "publish" if action == "publish" else "package")
    source = scope()
    need(source["candidateSHA"] == os.environ["GITHUB_SHA"], "Checkout mismatch")
    base = Path(os.environ["RUNNER_TEMP"])
    if action == "preflight":
        run("python3", "-B", "scripts/check-source-inputs.py")
        need(not gate["git"](ROOT, "tag", "--list", VERSION), "Release already tagged")
    elif action == "plugins":
        plugin["package"](ROOT, base / "bundle", source, os.environ.copy())
    elif action == "accept":
        shared["accept"](base, source, "tests/release/quickstarts_080.py")
    elif action == "publish":
        publish(base, source)
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(sys.argv[1])
