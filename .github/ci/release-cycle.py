#!/usr/bin/env python3
"""Trusted Actions entry point for a private release volume."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
delivery = runpy.run_path(str(ROOT / ".github/ci/reviewed-release.py"))
g = delivery["gate"]
WORKFLOW = ".github/workflows/release.yml"
PHASES = ("native-stage", "stage", "prepare-acceptance", "scan-controller", "packet", "promote", "latest")


def verify_image_attestations(bundle, digests):
    """Verify BuildKit OCI reference, attestation bytes and SPDX package inventory."""
    if "runner-ansible" in digests:
        oci = runpy.run_path(str(ROOT / ".github/ci/native-oci.py"))
        manifest = g["read"](bundle / "manifest.json")
        g["need"](g["is_native"](manifest["version"]) and set(digests) == g["targets_for"](manifest["version"]),
                  "Invalid native target set")
        for target in oci["TARGETS"]:
            for arch in oci["ARCHES"]:
                oci["inspect"](bundle / target, arch, revision=manifest["source_sha"],
                               version=manifest["version"], joined=True, expected=digests[target])
        return
    for image in ("controller", "runner-terraform", "runner-opentofu"):
        layout = bundle / image
        def blob(digest):
            algorithm, separator, value = digest.partition(":")
            g["need"](algorithm == "sha256" and separator and g["HASH"].fullmatch(value), "Invalid OCI digest")
            path = layout / "blobs/sha256" / value
            g["need"](g["sha"](path) == value, "OCI attestation digest differs")
            return g["read"](path)
        descriptors = blob(digests[image])["manifests"]
        runtime, = [d for d in descriptors if d.get("platform") == {"os": "linux", "architecture": "amd64"}]
        proofs = set()
        for descriptor in descriptors:
            annotations = descriptor.get("annotations", {})
            if (annotations.get("vnd.docker.reference.type") != "attestation-manifest"
                    or annotations.get("vnd.docker.reference.digest") != runtime["digest"]):
                continue
            for layer in blob(descriptor["digest"])["layers"]:
                if layer["mediaType"] != "application/vnd.in-toto+json":
                    continue
                statement = blob(layer["digest"])
                kind, contents = statement["predicateType"], statement["predicate"]
                if kind == "https://spdx.dev/Document" and contents.get("spdxVersion") and contents.get("packages"):
                    proofs.add("sbom")
                if kind == "https://slsa.dev/provenance/v1" and contents.get("buildDefinition") and contents.get("runDetails"):
                    proofs.add("provenance")
        g["need"](proofs == {"sbom", "provenance"}, "Missing packaged SPDX inventory or provenance for " + image)


def verify_producer(folder, version):
    producer = g["read"](folder / "producer.json")
    run = g["gh"]("actions/runs/" + g["run_id"](producer["producerRunID"]))
    g["need"](run["id"] == producer["producerRunID"] and run["path"] == WORKFLOW and run["repository"]["full_name"] == g["REPO"]
              and run["head_repository"]["full_name"] == g["REPO"] and run["head_branch"] == "main"
              and run["head_sha"] == producer["controlPlaneSHA"] and run["event"] == "workflow_dispatch"
              and run["status"] == "completed" and run["conclusion"] == "success"
              and producer["version"] == version, "Official producer run mismatch")
    if version == "v0.9.0":
        g["need"](run["run_attempt"] == producer["producerAttempt"] == 1, "Unexpected producer attempt")
    jobs = g["gh"]("actions/runs/" + str(run["id"]) + "/attempts/" +
                   g["run_id"](producer["producerAttempt"]) + "/jobs")
    if g["is_native"](version):
        for arch in g["CPUS"]:
            g["need"](any(j["name"] == "Private release / native / " + arch and j["conclusion"] == "success"
                          for j in jobs["jobs"]), "Missing successful native producer")
    g["need"](any(j["name"] == "Private release / stage" and j["conclusion"] == "success"
                  for j in jobs["jobs"]), "Successful build attempt required")


def check_phase(phase, env):
    expected = {"native-stage": "native", "promote": "promote", "latest": "latest"}.get(phase, "prepare")
    packet = env.get("PACKET", "")
    g["need"](env.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and env.get("GITHUB_JOB") == expected
              and env.get("GITHUB_REPOSITORY") == g["REPO"] and env.get("GITHUB_REF") == "refs/heads/main"
              and env.get("GITHUB_RUN_ATTEMPT") == "1" and env.get("GITHUB_REF_PROTECTED") == "true"
              and env.get("GITHUB_WORKFLOW_SHA") == env["GITHUB_SHA"]
              and (g["HASH"].fullmatch(packet) if expected in ("promote", "latest") else packet == ""),
              "Invalid private release job, attempt or packet selection")


def check_receipt(folder, receipt, review, head):
    data = review["packet"]
    g["check_frozen_index"](folder, data["bundleIndexSHA256"])
    manifest = folder / "bundle/manifest.json"
    g["need"](g["sha"](manifest) == data["manifestSHA256"] == receipt["accepted_manifest_sha256"]
              and g["sha"](folder / "review-packet.json") == review["packetSHA256"] == receipt["packet_sha256"]
              and receipt["main_sha"] == head and receipt["source_sha"] == data["candidateSHA"]
              and receipt["source_tree"] == data["candidateTree"] and receipt["digests"] == data["digests"]
              and receipt["source_oci_digest"] == data["sourceOCIDigest"]
              and receipt["corresponding_source"]["sha256"] == data["sourceArchiveSHA256"]
              and receipt["chart_archive_sha256"] == data["chartArchiveSHA256"]
              and all(receipt[k] == v for k, v in g["read"](manifest).items()),
              "Published receipt differs from reviewed private bundle")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=PHASES, nargs="?")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        for file in (ROOT / "licensing/release-scopes").glob("*.json"):
            scope = g["read"](file)
            g["scope_check"](scope, file.stem, {k: scope[k] for k in ("candidateSHA", "candidateTree")})
        for file in (ROOT / "licensing/artifact-reviews").glob("*.json"):
            record = g["read"](file)
            if "packet" in record:
                packet = record["packet"]
                digest = g["digest"](g["encode"](packet))
                g["need"](file.stem == packet["version"] + "-" + digest, "Review filename mismatch")
                g["review_check"](record, digest, packet)
        import unittest
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests/release"), pattern="test_release_cycle.py")
        sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
    version = os.environ["VERSION"]
    g["need"](args.phase and g["VERSION"].fullmatch(version) and "-" not in version, "Expected stable release version")
    if version == "v0.9.0":
        check_phase(args.phase, os.environ)
    scope, head, _ = g["trusted_main"]("licensing/release-scopes/" + version + ".json")
    g["need"](os.environ.get("GITHUB_WORKFLOW_REF") == g["REPO"] + "/" + WORKFLOW + "@refs/heads/main"
              and head == os.environ["GITHUB_SHA"] == g["git"](ROOT, "rev-parse", "HEAD"), "Trusted workflow required")
    if args.phase == "latest":
        packet = os.environ["PACKET"]
        review, _ = delivery["review"](version, packet)
        g["scope_check"](scope, version, {key: review[key] for key in ("candidateSHA", "candidateTree")})
        base = g["private_dir"](Path(os.environ["RELEASE_STORE"]))
        folder = g["private_dir"](base / version / review["candidateSHA"])
        receipt = g["read"](folder / "promotion.json")
        if version == "v0.9.0":
            check_receipt(folder, receipt, review, head)
        assets = g["plugin"]["asset_hashes"](folder / "bundle", scope)
        g["need"](receipt["packet_sha256"] == packet and receipt["main_sha"] == head
                  and receipt["cliAssets"] == assets == review["packet"]["cliAssets"],
                  "Latest requires the exact promoted plugin assets")
        ticket = delivery["create_draft"](version, packet, review, head, assets)
        delivery["upload_plugins"](ticket, folder / "bundle/kubectl-plugin", assets)
        os.environ["DRAFT_ID"] = str(ticket["draftID"])
        delivery["publish"](review, packet, head, assets)
        return
    candidate = ROOT.parent / "candidate"
    g["scope_check"](scope, version, g["source_id"](candidate))
    base = g["private_dir"](Path(os.environ["RELEASE_STORE"]))
    folder = g["private_dir"](base / version / scope["candidateSHA"])
    if args.phase in ("stage", "native-stage"):
        g["need"](not g["git"](ROOT, "ls-remote", "--tags", "https://github.com/" + g["REPO"],
                               "refs/tags/" + version), "Existing release tag")
    if args.phase not in ("stage", "native-stage"):
        verify_producer(folder, version)
    command = [sys.executable, "-B", str(ROOT / ".github/ci/release-gate.py"), args.phase,
               "--candidate", str(candidate), "--version", version, "--private", str(folder)]
    if args.phase == "scan-controller":
        command += ["--trivy-archive", str(base / "tools" / ("trivy_" + g["scanner_pin"](candidate)[0] + "_linux_amd64.tar.gz"))]
    if args.phase == "promote":
        record, _ = delivery["review"](version, os.environ["PACKET"])
        g["need"](g["sha"](folder / "review-packet.json") == record["packetSHA256"] and
                  g["sha"](folder / "producer.json") == record["packet"]["producerSHA256"], "Selected packet differs")
    if args.phase == "packet":
        raw = subprocess.check_output(command)
        target = folder / "review-packet.json"
        if target.exists():
            g["need"](target.read_bytes() == raw, "Packet changed after review preparation")
        else:
            with target.open("xb") as f:
                f.write(raw)
        print("Review packet SHA-256", g["digest"](raw))
    else:
        subprocess.run(command, check=True)
        if args.phase == "stage":
            bundle = folder / "bundle"
            verify_image_attestations(bundle, g["read"](bundle / "manifest.json")["digests"])


if __name__ == "__main__":
    main()
