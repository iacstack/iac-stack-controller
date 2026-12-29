# SPDX-License-Identifier: Apache-2.0
"""Read-only packaging contract. No transport, credentials or release authority."""
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[2]
gate = runpy.run_path(str(ROOT / ".github/ci/release-gate.py"))
need, read, sha = gate["need"], gate["read"], gate["sha"]
digest, encode = gate["digest"], gate["encode"]
cli = gate["plugin"]
IMAGES = ("controller", "runner-terraform", "runner-opentofu", "runner-ansible")
CPUS = ("amd64", "arm64")
TOOLS = ("terraform", "tofu")
DRIVERS = ("argo", "tekton")
N = r"(0|[1-9][0-9]*)"
STABLE = rf"v{N}\.{N}\.{N}"


def recipe(version, previous, mode):
    current = re.fullmatch(STABLE + r"(?:-rc\.([1-9][0-9]*))?", version)
    prior = re.fullmatch(STABLE, previous)
    need(current and prior and len("source-" + version) <= 128 and
         tuple(map(int, current.groups()[:3])) > tuple(map(int, prior.groups())),
         "Expected a newer stable or rc.N version and stable baseline")
    need(mode in ("diagnostic", "release"), "Unknown build mode")
    preview = current[4] is not None
    phases = ["reviewed-scope", "qualified-source", "private-custody",
              "native-build", "assemble-once", "verify-source-licenses-sbom-provenance",
              "security", "accept-package", "bilingual-documentation", "review-packet"]
    return dict(version=version, previous=previous, mode=mode,
                channel="rc" if preview else "stable", publication="DISABLED",
                build=[dict(target=t, platform="linux/" + a, tag=version) for a in CPUS for t in IMAGES],
                chart=dict(version=version[1:], appVersion=version),
                clients=sorted(cli["SUPPORTED"]), phases=phases,
                acceptance=[f"install/{d}/{t}" for d in DRIVERS for t in TOOLS] +
                [f"upgrade-rollback/argo/{t}" for t in TOOLS] +
                [f"quickstart/{a}/{d}/{t}" for a in CPUS for d in DRIVERS for t in TOOLS] +
                [f"native/{a}/{t}" for a in CPUS for t in IMAGES] +
                ["cli/" + p for p in sorted(cli["SUPPORTED"])],
                afterReview=[] if mode == "diagnostic" else [
                    "G2", "source", "anonymous-source-check", "copy-reviewed-digests",
                    "anonymous-asset-check", "prerelease-without-latest" if preview else "stable-then-latest"])


def payload(bundle, source, plan):
    """Hash the complete regular file set and bind each install input to the frozen revision."""
    rows = gate["inventory"](bundle)
    manifest = read(bundle / "manifest.json")
    version = plan["version"]
    need(manifest["version"] == version and manifest["source_sha"] == source["candidateSHA"]
         and manifest["source_tree"] == source["candidateTree"], "Wrong product or version")
    targets = manifest["digests"]
    need(set(targets) == {*IMAGES, "chart"}, "Missing or unexpected package")
    source_check = runpy.run_path(str(ROOT / ".github/ci/release-source.py"))
    source_check["check"](bundle, bundle / "manifest.json")
    chart = bundle / ("iacstack-controller-" + version[1:] + ".tgz")
    need(sha(chart) == manifest["chart_archive_sha256"], "Wrong chart archive")
    for name, expected in targets.items():
        folder = bundle / name
        root, = read(folder / "index.json")["manifests"]
        need(re.fullmatch(r"sha256:[0-9a-f]{64}", expected) and root["digest"] == expected,
             "OCI root differs")
        path = folder / "blobs/sha256" / expected[7:]
        need(sha(path) == expected[7:] and path.stat().st_size == root["size"], "Changed OCI bytes")
        doc = read(path)
        if name == "chart":
            layer, = doc["layers"]
            need(layer["mediaType"] == "application/vnd.cncf.helm.chart.content.v1.tar+gzip"
                 and layer["digest"] == "sha256:" + sha(chart)
                 and sha(folder / "blobs/sha256" / sha(chart)) == sha(chart), "Chart layer differs")
        else:
            platforms = [r["platform"]["architecture"] for r in doc["manifests"]
                         if r.get("platform", {}).get("os") == "linux"]
            need(sorted(platforms) == list(CPUS), "Missing or duplicate Linux image")
    assets = cli["asset_hashes"](bundle, dict(version=version, cliPlatforms=plan["clients"]))
    return dict(source, version=version, recipeSHA256=digest(encode(plan)),
                manifestSHA256=sha(bundle / "manifest.json"), cliAssets=assets,
                bundleIndexSHA256=digest(encode(dict(schema=1, files=rows))))


def compare(stage, source, plan):
    """Check the existing producer inventory before a rehearsal. Never write to the stage."""
    need(stage.is_dir() and not stage.is_symlink(), "Expected private stage")
    producer = read(stage / "producer.json")
    record = payload(stage / "bundle", source, plan)
    for key in ("candidateSHA", "candidateTree", "version", "manifestSHA256", "bundleIndexSHA256"):
        need(record[key] == producer[key], "Producer mismatch")
    need(sha(stage / "bundle-index.json") == record["bundleIndexSHA256"], "Staged inventory differs")
    scope = dict(source, version=plan["version"], cliPlatforms=plan["clients"])
    for target in plan["clients"]:
        archive = stage / "bundle/kubectl-plugin" / cli["filename"](plan["version"], target)
        cli["verify_archive"](archive, scope, target, producer["producerRunID"], producer["producerAttempt"])
    return record


def rehearsal(plan, expected, current, reports):
    """Advisory integrity check over privately collected acceptance inputs, never G2."""
    need(plan["mode"] == "release" and expected == current and
         current["recipeSHA256"] == digest(encode(plan)), "Diagnostic or changed package")
    binding = digest(encode(current))
    need(set(reports) == set(plan["acceptance"]), "Incomplete or extra acceptance cases")
    for case, path in reports.items():
        report = read(path)
        need(report["case"] == case and report["payloadSHA256"] == binding and
             report["status"] == "PASS" and report["cleanupComplete"] is True,
             "Acceptance evidence differs")
        if case.startswith("upgrade-rollback/"):
            need(report["previousVersion"] == plan["previous"] and report["identityPreserved"] is True
                 and report["rollbackComplete"] is True, "Incomplete rollback")
    return digest(encode({case: sha(path) for case, path in reports.items()}))
