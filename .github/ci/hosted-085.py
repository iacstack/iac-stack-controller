#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Two manual decisions for one distribution on protected main."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
shared = runpy.run_path(str(ROOT / ".github/ci/hosted-distribution.py"))
gate, plugin, need = shared["gate"], shared["plugin"], shared["need"]
VERSION = "v0.8.5"
WORKFLOW = ".github/workflows/release-085.yml"
SOURCE = "8d4e3b1e289d1bb7fc3c8e509ad00349e57b9b80"
PRODUCT = "807112f1629a83d1c05fe04538141920eb421d65b230561606b12192592665f4"
INPUTS = ("Dockerfile .dockerignore go.mod go.sum internal api charts cmd config scripts "
          "licensing LICENSES LICENSE NOTICE THIRD_PARTY_NOTICES.md examples").split()


def context(env, job):
    need(env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
         and env.get("GITHUB_WORKFLOW_REF") == gate["REPO"] + "/" + WORKFLOW + "@refs/heads/main"
         and env.get("GITHUB_REF") == "refs/heads/main" and env.get("GITHUB_JOB") == job
         and env.get("VERSION") == VERSION and env.get("GITHUB_REPOSITORY") == gate["REPO"],
         "Unexpected release context")


def source():
    snapshot = subprocess.check_output(["git", "ls-tree", "-z", "HEAD", "--", *INPUTS], cwd=ROOT)
    need(gate["digest"](snapshot) == PRODUCT, "Product inputs differ from the qualified PR")
    return dict(gate["source_id"](ROOT), version=VERSION, cliPlatforms=sorted(plugin["SUPPORTED"]))


def preflight():
    shared["run"]("python3", "-B", "scripts/check-source-inputs.py")
    need(not gate["git"](ROOT, "tag", "--list", VERSION), "Already tagged")
    need(shared["api"]("commits/main")["sha"] == os.environ["GITHUB_SHA"]
         and shared["api"]("releases/latest")["tag_name"] == "v0.8.0", "Release base changed")
    run = shared["api"]("actions/runs/" + gate["run_id"](int(os.environ["EVIDENCE_RUN_ID"])))
    need(run["path"] == ".github/workflows/validate.yml" and run["event"] == "pull_request"
         and run["head_sha"] == SOURCE and run["head_repository"]["full_name"] == gate["REPO"]
         and run["conclusion"] == "success", "Missing successful product PR validation")
    typed = shared["api"]("actions/runs/52134343294")
    need(typed["path"] == ".github/workflows/iacstack-kind-e2e.yml" and typed["event"] == "workflow_dispatch"
         and typed["head_sha"] == SOURCE and typed["head_repository"]["full_name"] == gate["REPO"]
         and typed["conclusion"] == "success", "Missing typed input qualification")
    jobs = shared["api"](f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
    passed = {j["name"] for j in jobs if j["conclusion"] == "success"}
    need({"CI gate", "controller", "contract", "helm", "documentation / build", "security / CodeQL / Go",
          "security / govulncheck / Go", "security / Trivy / controller", "smoke / Kind / tofu / smoke"}
         <= passed, "Missing CI checks for the product")


def packet(base, src):
    # This step only runs after the CLI, scan, real Kind cases and cleanup pass.
    bundle = base / "bundle"
    manifest, assets = shared["verify"](bundle, src)
    digest = gate["digest"](gate["encode"](shared["index"](bundle)))
    need(digest == os.environ["ACCEPTED"], "Bundle changed during acceptance")
    data = dict(src, run=os.environ["GITHUB_RUN_ID"], attempt=os.environ["GITHUB_RUN_ATTEMPT"],
                previousVersion="v0.8.0", productCI=os.environ["EVIDENCE_RUN_ID"], typedInputs=52134343294,
                bundleSHA256=digest, manifestSHA256=gate["sha"](bundle / "manifest.json"),
                sourceSHA256=manifest["source_archive_sha256"], sourceOCI=manifest["source_oci_digest"],
                upstreamReportSHA256=manifest["upstream_sources"]["sha256"],
                upstreamIndexSHA256=manifest["upstream_sources"]["source_index_sha256"],
                scanSHA256=gate["sha"](base / "scan.json"), digests=manifest["digests"],
                chartSHA256=manifest["chart_archive_sha256"], cliAssets=assets)
    target = base / "review-085.json"
    gate["write"](target, data)
    print("Review packet SHA-256", gate["sha"](target))
    print(json.dumps(data, indent=2))


def approved(run, env, digest):
    return (run["event"] == "workflow_dispatch" and run["path"] == WORKFLOW
            and run["head_repository"]["full_name"] == gate["REPO"] and run["head_branch"] == "main"
            and run["head_sha"] == env["GITHUB_SHA"] and run["actor"]["login"] == env["GITHUB_ACTOR"]
            and run["display_title"] == "Approve v0.8.5 " + digest and run["conclusion"] == "success"
            and str(run["id"]) != env["GITHUB_RUN_ID"])


def wait_for_review(base):
    digest = gate["sha"](base / "review-085.json")
    deadline = time.monotonic() + 5400
    print("Awaiting manual review of", digest, flush=True)
    while time.monotonic() < deadline:
        runs = shared["api"]("actions/workflows/release-085.yml/runs?event=workflow_dispatch&branch=main")
        for run in runs["workflow_runs"]:
            if approved(run, os.environ, digest):
                jobs = shared["api"](f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
                if not any(job["name"] == "approve" and job["conclusion"] == "success" for job in jobs):
                    continue
                need(shared["api"]("commits/main")["sha"] == os.environ["GITHUB_SHA"], "Main moved")
                need(gate["digest"](gate["encode"](shared["index"](base / "bundle"))) ==
                     gate["read"](base / "review-085.json")["bundleSHA256"], "Reviewed bytes changed")
                print("Approved by manual dispatch", run["id"])
                return
        time.sleep(20)
    raise TimeoutError("No G2 for this exact package. Nothing uploaded.")


def notes(src, manifest):
    lines = ["## IaC Stack Controller 0.8.5", "",
             "Publish selected public outputs and consume typed values from direct dependencies "
             "with managed claims. Collect optional execution metadata and inspect execution and drift "
             "separately in the CLI. Confirmed destroys keep their result across reconciliations.", "",
             "Start with [Terraform and NGINX on Kind](https://iacstack.io/docs/getting-started/quickstart-nginx/) "
             "or [siga o guia em português](https://iacstack.io/pt-br/docs/getting-started/quickstart-nginx/). "
             "See the [Argo and Tekton Quickstarts](https://iacstack.io/docs/getting-started/).", "",
             "Upgrading from 0.8.0? [Update the seven CRDs in place](https://iacstack.io/docs/operations/helm-lifecycle/) "
             "before upgrading the controller. Test rollback before enabling outputs, inputRefs or executionData. "
             "Keep sensitive values out of these fields.", "",
             "Use matching v0.8.5 components. Verify the plugin ZIP with kubectl-iacstack-SHA256SUMS. "
             "The iacstack.yaml asset is a local Krew manifest.", "", "## Linux amd64 distribution", "",
             "~~~sh", "helm pull oci://ghcr.io/iacstack/charts/iacstack-controller --version 0.8.5",
             "oras pull ghcr.io/iacstack/iacstack-controller@" + manifest["source_oci_digest"], "~~~", "",
             "Source commit " + src["candidateSHA"], "", "Source archive SHA-256 " + manifest["source_archive_sha256"], ""]
    for name, digest in sorted(manifest["digests"].items()):
        ref = "charts/iacstack-controller:0.8.5" if name == "chart" else "iacstack-" + name + ":" + VERSION
        lines.append("- ghcr.io/iacstack/" + ref + " · " + digest)
    return "\n".join(lines)


def main(action):
    context(os.environ, "publish" if action == "publish" else "package")
    src = source()
    need(src["candidateSHA"] == os.environ["GITHUB_SHA"], "Checkout mismatch")
    base = Path(os.environ["RUNNER_TEMP"])
    if action == "preflight":
        preflight()
    elif action == "plugins":
        plugin["package"](ROOT, base / "bundle", src, os.environ.copy())
    elif action == "accept":
        shared["accept"](base, src, "tests/release/quickstarts_085.py")
    elif action == "packet":
        packet(base, src)
    elif action == "review":
        wait_for_review(base)
    elif action == "publish":
        shared["publish"](base, src, "v0.8.0", notes)
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(sys.argv[1])
