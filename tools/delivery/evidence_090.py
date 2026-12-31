# SPDX-License-Identifier: Apache-2.0
"""Exact Controller 0.9 receipts. Verification has no promotion authority."""
import runpy
import sys

import distribution as d

g, k, need = d.g, d.k, d.need
FILE = "package-evidence.json"
PREVIOUS = "v0.8.7"
BASELINE = "2fea7118718dfc63e09d5a1c9036b98c8c3d29af"
CASES = {f"{mode}-{engine}-{tool}": dict(mode=mode, engine=engine, tool=tool)
         for mode, engine in (("install", "argo"), ("install", "tekton"), ("upgrade-rollback", "argo"))
         for tool in ("terraform", "tofu")}
IMAGES = {cpu + "/" + image for cpu in k.CPUS for image in k.IMAGES}


def digest(value):
    return k.digest(k.encode(value))


def client(row, identity, target, run, checksum, *, sealed=False):
    # Reconstruct only approved fields. Never transport paths, output, credentials or logs.
    report = dict(platform=target, version=identity["version"], candidateSHA=identity["candidateSHA"],
                  assetSHA256=checksum, status="PASS", cleanInstall=True, pluginDiscovered=True,
                  helpVerified=True, versionVerified=True)
    bound = dict(report, candidateTree=identity["candidateTree"], producerRunID=int(run), producerAttempt=1)
    need(k.encode(row) == k.encode(bound if sealed else report), "CLI installation evidence differs")
    return bound


def scope_digest(identity):
    # Technical input identity only. No human approval inferred.
    return digest(dict(source=identity, workflow=d.PATH, targets=sorted(d.cli["SUPPORTED"])))


def native(folder, identity, run):
    row = g["read"](folder / "producer.json")
    expected = dict(identity, controlPlaneSHA=identity["candidateSHA"], platform="linux/" + folder.name,
                    scopeSHA256=scope_digest(identity), producerRunID=int(run), producerAttempt=1,
                    indexes={n: g["read"](folder / n / "index.json")["manifests"][0]["digest"] for n in k.IMAGES},
                    inventories={n: g["sha"](folder / (n + "-inventory.json")) for n in k.IMAGES})
    need(k.encode(row) == k.encode(expected), "Native producer, inventory or index changed")


def applicability(bundle, manifest):
    # The existing verifier inspects the source tar, Helm legal files, combined
    # descriptors, inventories, engines and kubectl against both native producers.
    scripts = d.root / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        verifier = runpy.run_path(str(scripts / "verify-upstream-source-artifacts.py"))
        manifest["upstream_sources"] = verifier["verify"](bundle, d.root)
        (bundle / "manifest.json").write_bytes(k.encode(manifest))
        need(verifier["check_record"](bundle, d.root) == manifest["upstream_sources"],
             "Unverified source applicability")
    finally:
        sys.path.pop(0)


def binding(packet):
    return dict(reviewSHA256=digest(packet), producer=packet["producer"], source=packet["source"],
                manifestSHA256=digest(packet["manifest"]), bundleIndexSHA256=packet["index"])


def image_configs(packet):
    bundle = d.BASE / "bundle"
    return {name: g["linux_image_config"](bundle / target, packet["manifest"]["digests"][target], cpu)
            for name in sorted(IMAGES) for cpu, target in [name.split("/")]}


def inputs(packet):
    source = packet["source"]
    manifest = packet["manifest"]
    bundle = d.BASE / "bundle"
    chart = bundle / d.CHART
    need(g["git"](d.root, "rev-parse", "refs/tags/" + PREVIOUS + "^{commit}") == BASELINE,
         "Wrong prior release revision")
    crds = g["crd_inventory"](d.root, source["candidateSHA"], PREVIOUS, chart)
    configs = image_configs(packet)
    binaries = {g["read"](bundle / "native/amd64" / (target + "-inventory.json"))["binaries"]["usr/local/bin/iacstack"]
                for target in k.IMAGES if target != "controller"}
    need(len(binaries) == 1, "Packaged runner CLI differs")
    images = {target: dict(config=configs["amd64/" + target], digest=manifest["digests"][target])
              for target in k.IMAGES}
    return dict(**source, **crds, previousVersion=PREVIOUS, previousSHA=BASELINE,
        reviewSHA256=digest(packet), manifestSHA256=digest(manifest),
        cliSHA256=k.checksum(binaries.pop()), chartSHA256=g["sha"](chart), images=images,
        digests=manifest["digests"])


def summarize_scan(raw, config):
    need(raw.get("SchemaVersion") == 2 and raw["Metadata"]["ImageID"] == config
         and isinstance(raw["Results"], list) and raw["Results"], "Missing or wrong native Trivy results")
    critical = high_fixable = 0
    for result in raw["Results"]:
        findings = result.get("Vulnerabilities", [])
        need(isinstance(findings, list) and result.get("Target"), "Invalid Trivy result")
        for v in findings:
            need(v["Severity"] in {"UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"}, "Unknown severity")
            critical += v["Severity"] == "CRITICAL"
            high_fixable += v["Severity"] == "HIGH" and bool(v.get("FixedVersion"))
    return dict(critical=critical, highFixable=high_fixable,
                status="REVIEW" if critical or high_fixable else "PASS")


def validate(row, packet):
    """Recheck the sanitized evidence against the recovered bytes before any write."""
    need(set(row) == {"schema", "binding", "scanner", "scans", "cases", "inputsSHA256"}
         and type(row["schema"]) is int and row["schema"] == 1
         and k.encode(row["binding"]) == k.encode(binding(packet)), "Stale package evidence")
    version, pin = g["scanner_pin"](d.root)
    need(row["scanner"] == dict(version=version, archiveSHA256=pin)
         and set(row["scans"]) == IMAGES and set(row["cases"]) == set(CASES), "Incomplete evidence matrix")
    need(row["inputsSHA256"] == digest(inputs(packet)), "Acceptance inputs differ")
    reports = set()
    configs = image_configs(packet)
    for key, entry in row["scans"].items():
        cpu, name = key.split("/")
        need(set(entry) == {"image", "platform", "digest", "config", "reportSHA256",
                             "critical", "highFixable", "status"}
             and entry["image"] == name and entry["platform"] == "linux/" + cpu
             and entry["digest"] == packet["manifest"]["digests"][name] and entry["config"] == configs[key]
             and all(type(entry[field]) is int and entry[field] >= 0 for field in ("critical", "highFixable")),
             "Image scan evidence differs")
        clear = entry["critical"] == entry["highFixable"] == 0
        need(entry["status"] == ("PASS" if clear else "REVIEW"), "Inconsistent scan finding counts")
        need(clear or name != "controller", "Controller security threshold failed")
        reports.add(k.checksum(entry["reportSHA256"]))
    for name, case in CASES.items():
        record = row["cases"][name]
        expected = dict(case, reportSHA256=k.checksum(record["reportSHA256"]), clean=True, ready=True)
        if case["mode"] == "upgrade-rollback":
            expected.update(previousVersion=PREVIOUS, preserved=True, rollbackReady=True, restored=True)
        need(k.encode(record) == k.encode(expected), "Package acceptance incomplete")
        reports.add(record["reportSHA256"])
    need(len(reports) == len(IMAGES) + len(CASES), "Duplicate evidence hash")


def summarize_cases(folder, packet, source_inputs):
    """Re-use the existing checks of real config IDs, CRD UIDs and state continuity."""
    need(g["sha"](folder / "acceptance-inputs.json") == digest(source_inputs), "Changed acceptance inputs")
    need(not any((folder / name).is_symlink() for name in ("cases", "acceptance-cli", "reports")),
         "Linked acceptance directory")
    cases = []
    summaries = {}
    reports = folder / "reports"
    reports.mkdir(exist_ok=True, mode=0o700)
    for name, case in CASES.items():
        path = folder / "cases" / (name + ".json")
        data = g["read"](path)
        need(data["status"] == "PASS" and data["assertionsComplete"] is True
             and data["cleanupComplete"] is True and type(data["exitCode"]) is int,
             "Incomplete package check")
        recorded = dict(case, reportSHA256=g["sha"](path), ready=data["ready"], clean=data["cleanupComplete"])
        actual = dict(case, id=name, digests=packet["manifest"]["digests"], reportSHA256=recorded["reportSHA256"])
        if case["mode"] == "upgrade-rollback":
            actual.update(previousVersion=PREVIOUS)
            before = data["before"]
            need(data["previousSHA"] == source_inputs["previousSHA"]
                 and all(type(before[k]) is str and before[k].strip() for k in ("uid", "lineage"))
                 and data["identityPreserved"] is True and data["rollbackComplete"] is True,
                 "Unbound baseline or incomplete rollback")
            recorded.update(previousVersion=PREVIOUS, preserved=data["identityPreserved"],
                            rollbackReady=data["rollbackReady"], restored=data["restored"] == before)
        cases.append(actual)
        summaries[name] = recorded
        copy = reports / actual["reportSHA256"]
        if not copy.exists():
            with copy.open("xb") as out:
                out.write(path.read_bytes())
    g["check_acceptance_receipts"](folder, dict(cases=cases), packet["manifest"], digest(packet["manifest"]),
                                   packet["source"], source_inputs)
    return summaries
