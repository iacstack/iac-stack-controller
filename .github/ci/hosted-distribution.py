#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Artifact inspection and transport shared by version-bound hosted releases."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[2]
cycle = runpy.run_path(str(ROOT / ".github/ci/release-cycle.py"))
gate, delivery = cycle["g"], cycle["delivery"]
plugin, need, sha = gate["plugin"], gate["need"], gate["sha"]
api = delivery["api"]


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def index(bundle):
    return {"schema": 1, "files": gate["inventory"](bundle)}


def verify(bundle, source):
    version = source["version"]
    manifest = gate["read"](bundle / "manifest.json")
    gate["manifest_check"](manifest, version, source)
    cycle["verify_image_attestations"](bundle, manifest["digests"])
    return manifest, plugin["asset_hashes"](bundle, source)


def accept(base, source, quickstart):
    version = source["version"]
    bundle = base / "bundle"
    manifest, _ = verify(bundle, source)
    for target in plugin["platforms"](source):
        archive = bundle / "kubectl-plugin" / plugin["filename"](version, target)
        plugin["verify_archive"](archive, source, target, os.environ["GITHUB_RUN_ID"],
                                 os.environ["GITHUB_RUN_ATTEMPT"])
        if target == "linux/amd64":
            cli = base / "kubectl-iacstack"
            with zipfile.ZipFile(archive) as z:
                cli.write_bytes(z.read("kubectl-iacstack"))
            cli.chmod(0o700)
            run("python3", "-B", quickstart, cli, bundle / ("iacstack-controller-" + version[1:] + ".tgz"))
    for name in sorted(gate["TARGETS"] - {"chart"}):
        image = "iacstack-" + name + ":" + version
        info, = json.loads(subprocess.check_output(["docker", "image", "inspect", image]))
        labels = info["Config"]["Labels"]
        index_digest = manifest["digests"][name]
        config = gate["linux_image_config"](bundle / name, index_digest)
        need(info["Id"] == config or (info["Id"] == index_digest and
             (info.get("Descriptor") or {}).get("digest") == index_digest), "Staged image digest mismatch")
        need(labels["org.opencontainers.image.revision"] == source["candidateSHA"]
             and labels["org.opencontainers.image.version"] == version, "Image identity mismatch")
        run("docker", "run", "--network", "none", "--rm", "--read-only", image,
            *(["--help"] if name == "controller" else
              ["-euc", "iacstack --help && " + ("tofu" if name.endswith("opentofu") else "terraform") + " version"]))
    report = base / "scan.json"
    run("trivy", "image", "--image-src", "docker", "--scanners", "vuln", "--timeout", "10m",
        "--format", "json", "--output", report, "iacstack-controller:" + version)
    raw = json.loads(report.read_text())
    results = raw["Results"]
    need(raw["SchemaVersion"] == 2 and results and not any(v["Severity"] == "CRITICAL" or
         (v["Severity"] == "HIGH" and v.get("FixedVersion"))
         for target in results for v in target.get("Vulnerabilities", [])), "Controller scan failed")
    digest = gate["digest"](gate["encode"](index(bundle)))
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("digest=" + digest, file=out)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print("Verified distribution", digest, manifest["digests"], file=out)
    return digest


def publish(base, source, previous, notes):
    bundle, revision = base / "bundle", source["candidateSHA"]
    checksum = os.environ["ACCEPTED"]
    inventory = index(bundle)
    need(gate["digest"](gate["encode"](inventory)) == checksum, "Transport changed the accepted bundle")
    gate["write"](base / "bundle-index.json", inventory)
    version = source["version"]
    manifest, assets = verify(bundle, source)
    need(api("commits/main")["sha"] == revision, "main moved during packaging")
    need(api("releases/latest")["tag_name"] == previous, "Unexpected previous release")
    ticket = delivery["create_draft"](version, checksum, source, revision, assets)
    delivery["upload_plugins"](ticket, bundle / "kubectl-plugin", assets)
    args = SimpleNamespace(private=base, candidate=ROOT, version=version)
    gate["transfer_verified"](args, revision, sha(bundle / "manifest.json"), checksum)
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "DOCKER_CONFIG": tmp}
        for target, digest in manifest["digests"].items():
            if target == "chart":
                run("helm", "pull", "oci://ghcr.io/iacstack/charts/iacstack-controller",
                    "--version", version[1:], "--destination", tmp, env=env)
                need(sha(Path(tmp) / ("iacstack-controller-" + version[1:] + ".tgz")) == manifest["chart_archive_sha256"],
                     "Chart differs after download")
            else:
                repo = "ghcr.io/iacstack/iacstack-" + target
                ref = repo + ":" + version
                run("docker", "pull", "--platform", "linux/amd64", ref, env=env)
                info = json.loads(subprocess.check_output(["docker", "inspect", ref], env=env))[0]
                need(repo + "@" + digest in info["RepoDigests"], "Downloaded image differs")
    delivery["verify_assets"](delivery["draft"](ticket)["assets"], assets)
    need(api("commits/main")["sha"] == revision, "main moved before publication")
    release = api("releases/" + str(ticket["draftID"]), "PATCH",
                  dict(draft=False, prerelease=False, make_latest="true", body=notes(source, manifest)))
    need(api("releases/latest")["id"] == release["id"] and api("commits/" + version)["sha"] == revision,
         "Verify published Latest and tag")
    print(release["html_url"])
