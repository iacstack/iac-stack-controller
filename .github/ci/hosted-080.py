#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""One manual, version-bound hosted distribution of the 0.8 product."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[2]
cycle = runpy.run_path(str(ROOT / ".github/ci/release-cycle.py"))
gate, delivery = cycle["g"], cycle["delivery"]
plugin, need, sha = gate["plugin"], gate["need"], gate["sha"]
api = delivery["api"]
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


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def index(bundle):
    return {"schema": 1, "files": gate["inventory"](bundle)}


def verify(bundle, source):
    manifest = gate["read"](bundle / "manifest.json")
    gate["manifest_check"](manifest, VERSION, source)
    cycle["verify_image_attestations"](bundle, manifest["digests"])
    return manifest, plugin["asset_hashes"](bundle, source)


def accept(base, source):
    bundle = base / "bundle"
    manifest, _ = verify(bundle, source)
    for target in plugin["platforms"](source):
        archive = bundle / "kubectl-plugin" / plugin["filename"](VERSION, target)
        plugin["verify_archive"](archive, source, target, os.environ["GITHUB_RUN_ID"],
                                 os.environ["GITHUB_RUN_ATTEMPT"])
        if target == "linux/amd64":
            cli = base / "kubectl-iacstack"
            with zipfile.ZipFile(archive) as z:
                cli.write_bytes(z.read("kubectl-iacstack"))
            cli.chmod(0o700)
            run("python3", "-B", "tests/release/quickstarts_080.py", cli, bundle / "iacstack-controller-0.8.0.tgz")
    for name in sorted(gate["TARGETS"] - {"chart"}):
        image = "iacstack-" + name + ":" + VERSION
        labels = json.loads(subprocess.check_output(["docker", "inspect", image]))[0]["Config"]["Labels"]
        need(labels["org.opencontainers.image.revision"] == source["candidateSHA"]
             and labels["org.opencontainers.image.version"] == VERSION, "Image identity mismatch")
        run("docker", "run", "--network", "none", "--rm", "--read-only", image,
            *(["--help"] if name == "controller" else
              ["-euc", "iacstack --help && " + ("tofu" if name.endswith("opentofu") else "terraform") + " version"]))
    report = base / "scan.json"
    run("trivy", "image", "--image-src", "docker", "--scanners", "vuln", "--timeout", "10m",
        "--format", "json", "--output", report, "iacstack-controller:" + VERSION)
    results = json.loads(report.read_text())["Results"]
    need(results and not any(v["Severity"] == "CRITICAL" or
         (v["Severity"] == "HIGH" and v.get("FixedVersion"))
         for target in results for v in target.get("Vulnerabilities", [])), "Controller scan failed")
    digest = gate["digest"](gate["encode"](index(bundle)))
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("digest=" + digest, file=out)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print("Verified distribution", digest, manifest["digests"], file=out)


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
    bundle, revision = base / "bundle", source["candidateSHA"]
    checksum = os.environ["ACCEPTED"]
    inventory = index(bundle)
    need(gate["digest"](gate["encode"](inventory)) == checksum, "Transport changed the accepted bundle")
    gate["write"](base / "bundle-index.json", inventory)
    manifest, assets = verify(bundle, source)
    need(api("commits/main")["sha"] == revision, "main moved during packaging")
    need(api("releases/latest")["tag_name"] == "v0.6.0", "Unexpected previous release")
    ticket = delivery["create_draft"](VERSION, checksum, source, revision, assets)
    delivery["upload_plugins"](ticket, bundle / "kubectl-plugin", assets)
    args = SimpleNamespace(private=base, candidate=ROOT, version=VERSION)
    gate["transfer_verified"](args, revision, sha(bundle / "manifest.json"), checksum)
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "DOCKER_CONFIG": tmp}
        for target, digest in manifest["digests"].items():
            if target == "chart":
                run("helm", "pull", "oci://ghcr.io/iacstack/charts/iacstack-controller",
                    "--version", VERSION[1:], "--destination", tmp, env=env)
                need(sha(Path(tmp) / "iacstack-controller-0.8.0.tgz") == manifest["chart_archive_sha256"],
                     "Chart differs after download")
            else:
                repo = "ghcr.io/iacstack/iacstack-" + target
                ref = repo + ":" + VERSION
                run("docker", "pull", "--platform", "linux/amd64", ref, env=env)
                info = json.loads(subprocess.check_output(["docker", "inspect", ref], env=env))[0]
                need(repo + "@" + digest in info["RepoDigests"], "Downloaded image differs")
    delivery["verify_assets"](delivery["draft"](ticket)["assets"], assets)
    need(api("commits/main")["sha"] == revision, "main moved before publication")
    release = api("releases/" + str(ticket["draftID"]), "PATCH",
                  dict(draft=False, prerelease=False, make_latest="true", body=notes(source, manifest)))
    need(api("releases/latest")["id"] == release["id"] and api("commits/" + VERSION)["sha"] == revision,
         "Verify published Latest and tag")
    print(release["html_url"])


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
        accept(base, source)
    elif action == "publish":
        publish(base, source)
    else:
        raise ValueError(action)


if __name__ == "__main__":
    main(sys.argv[1])
