# SPDX-License-Identifier: Apache-2.0
"""Two isolated native disks. Only bounded review metadata crosses the boundary.

No upload, token, publication or workflow-dispatch capability. Gate decisions
must be read from protected main by the trusted coordinator, never from a PR.
"""
import re
import runpy
from pathlib import Path
import time
import subprocess

ROOT = Path(__file__).resolve().parents[2]
pkg = runpy.run_path(str(ROOT / "tools/delivery/package.py"))
oci = runpy.run_path(str(ROOT / ".github/ci/native-oci.py"))
source = runpy.run_path(str(ROOT / ".github/ci/release-source.py"))
gate = pkg["gate"]
need, digest, encode, read = (gate[k] for k in ("need", "digest", "encode", "read"))
CPUS, IMAGES = oci["ARCHES"], oci["TARGETS"]
SOURCE = ("candidateSHA", "candidateTree")
BINDING = {*SOURCE, "version", "previousVersion", "run", "attempt", "controlPlaneSHA",
           "scopeSHA256", "qualificationSHA256", "documentationSHA256"}
COMMON = {"chartSHA256", "scanSHA256", "acceptanceSHA256",
          "inventorySHA256", "localIndexSHA256"}
PRIMARY = {"sourceSHA256", "sourceOCI", "chartOCI", "upstreamSHA256"}


def checksum(value, prefix=""):
    need(isinstance(value, str) and re.fullmatch(prefix + "[a-f0-9]{64}", value), "Invalid digest")
    return value


def binding(identity):
    need(set(identity) == BINDING, "Unexpected release identity")
    for key in (*SOURCE, "controlPlaneSHA"):
        need(gate["SHA"].fullmatch(identity[key]), "Invalid source")
    for key in ("scopeSHA256", "qualificationSHA256", "documentationSHA256"):
        checksum(identity[key])
    for key in ("run", "attempt"):
        need(type(identity[key]) is int and identity[key] > 0, "Invalid producer attempt")
    version = identity["version"]
    need(gate["is_native"](version) and "-" not in version, "Expected stable native release")
    return pkg["recipe"](version, identity["previousVersion"], "release")


def descriptor(row, arch):
    # Dropping unrecognized metadata would change the digest of the final index.
    keys = {"digest", "size", "platform", "mediaType", "annotations"}
    need({"digest", "size", "platform", "mediaType"} <= set(row) <= keys, "Unknown descriptor field")
    checksum(row["digest"], "sha256:")
    need(type(row["size"]) is int and 0 < row["size"] < 2**32 and
         row["mediaType"] == "application/vnd.oci.image.manifest.v1+json", "Wrong OCI descriptor")
    if row["platform"] == {"os": "linux", "architecture": arch}:
        need("annotations" not in row, "Unexpected runtime annotation")
        return
    need(row["platform"] == {"os": "unknown", "architecture": "unknown"}, "Unexpected platform")
    annotations = row["annotations"]
    need(set(annotations) == {"vnd.docker.reference.digest", "vnd.docker.reference.type"} and
         annotations["vnd.docker.reference.type"] == "attestation-manifest", "Unknown attestation")
    checksum(annotations["vnd.docker.reference.digest"], "sha256:")


def owned(plan, arch, standalone=False):
    """The Linux ARM64 ZIP is produced and accepted on ARM64, never reconstructed on x64."""
    if standalone:
        return ["linux/" + arch]
    return [t for t in plan["clients"] if (t == "linux/arm64") == (arch == "arm64")]


def metadata(hashes, identity, *, system=None):
    cli = gate["plugin"]
    plan = binding(identity)
    if system is not None:
        need(system in ("linux", "windows", "darwin"), "Unsupported delivery phase")
        plan["clients"] = [system + "/" + arch for arch in CPUS]
    expected = {cli["filename"](plan["version"], t) for t in plan["clients"]}
    need(set(hashes) == expected, "Incomplete client set")
    for value in hashes.values():
        checksum(value)
    scope = dict(version=plan["version"], cliPlatforms=plan["clients"])
    manifest = cli["manifest_bytes"](scope, hashes)
    name, sums = cli["KREW"], cli["CHECKSUMS"]
    if system in ("windows", "darwin"):
        name, sums = f"iacstack-{system}.yaml", f"kubectl-iacstack-{system}-SHA256SUMS"
    checksums = cli["checksum_list"]({**hashes, name: digest(manifest)})
    return {name: manifest, sums: checksums}


def validate(receipt, arch, identity, *, standalone=False):
    plan = binding(identity)
    primary = PRIMARY if arch == "amd64" else set()
    need(arch in CPUS and receipt["arch"] == arch and receipt["identity"] == identity and
         set(receipt) == {"arch", "identity", "descriptors", "cliAssets"} | COMMON | primary,
         "Mixed attempt, platform or unapproved metadata")
    for key in COMMON:
        checksum(receipt[key])
    need(set(receipt["descriptors"]) == set(IMAGES), "Incomplete native targets")
    for entries in receipt["descriptors"].values():
        need(2 <= len(entries) <= 8 and entries[0]["platform"]["os"] == "linux", "Noncanonical layout")
        for row in entries:
            descriptor(row, arch)
    if primary:
        for key in PRIMARY:
            checksum(receipt[key], "sha256:" if key.endswith("OCI") else "")
    expected = {gate["plugin"]["filename"](plan["version"], t) for t in owned(plan, arch, standalone)}
    need(set(receipt["cliAssets"]) == expected, "Wrong CLI producer set")
    for value in receipt["cliAssets"].values():
        checksum(value)
    need(len(encode(receipt)) <= 65536, "Oversize receipt")


def measure(folder, arch, identity, *, standalone=False):
    """Reopen native bytes, verify OCI contents and emit no paths, logs or raw reports."""
    plan = binding(identity)
    need(arch in CPUS, "Wrong CPU")
    local = gate["private_dir"](folder)
    before = digest(encode(gate["inventory"](local)))
    descriptors, inventories = {}, {}
    for target in IMAGES:
        config, rows = oci["inspect"](local / target, arch, revision=identity["candidateSHA"],
                                      version=plan["version"])
        descriptors[target] = sorted(rows, key=lambda d: d["platform"]["os"] != "linux")
        path = local / (target + "-inventory.json")
        record = read(path)
        need(record["config"] == config and record["target"] == target and
             record["platform"] == "linux/" + arch and record["revision"] == identity["candidateSHA"],
             "Wrong inventory binding")
        if target == "controller":
            scan = read(local / "scan.json")
            need(scan["SchemaVersion"] == 2 and scan["Metadata"]["ImageID"] == config and
                 isinstance(scan["Results"], list) and scan["Results"], "Missing native scan")
            for item in scan["Results"]:
                for vuln in item.get("Vulnerabilities") or []:
                    need(vuln["Severity"] != "CRITICAL" and not
                         (vuln["Severity"] == "HIGH" and vuln.get("FixedVersion")), "Controller threshold")
        inventories[target] = gate["sha"](path)
    chart = local / ("iacstack-controller-" + plan["version"][1:] + ".tgz")
    subprocess.run(["bash", ROOT / ".github/ci/check-native-chart.sh", chart, plan["version"]],
                   check=True, stdout=subprocess.DEVNULL)
    report = read(local / "acceptance.json")
    required = {case for case in plan["acceptance"] if
                case.startswith(("quickstart/" + arch + "/", "native/" + arch + "/")) or
                case in {"cli/" + t for t in owned(plan, arch, standalone)} or
                (arch == "amd64" and case.startswith(("install/", "upgrade-rollback/")))}
    need(report["identity"] == identity and set(report["cases"]) == required, "Wrong acceptance coverage")
    for row in report["cases"].values():
        need(row["status"] == "PASS" and row["cleanupComplete"] is True, "Failed or incomplete case")
        checksum(row["reportSHA256"])
        need(gate["sha"](local / "reports" / row["reportSHA256"]) == row["reportSHA256"], "Changed report")
    cli = gate["plugin"]
    scope = dict(version=plan["version"], cliPlatforms=plan["clients"], **{k: identity[k] for k in SOURCE})
    folder = local / "kubectl-plugin"
    assets = {}
    for target in owned(plan, arch, standalone):
        path = folder / cli["filename"](plan["version"], target)
        cli["verify_archive"](path, scope, target, identity["run"], identity["attempt"])
        assets[path.name] = cli["checksum"](path)
    need(set(assets) == {path.name for path in folder.iterdir()}, "Unreviewed local CLI asset")
    result = dict(identity=identity, arch=arch, descriptors=descriptors,
                  localIndexSHA256=before,
                  inventorySHA256=digest(encode(inventories)), chartSHA256=gate["sha"](chart),
                  cliAssets=assets, scanSHA256=gate["sha"](local / "scan.json"),
                  acceptanceSHA256=gate["sha"](local / "acceptance.json"))
    if arch == "amd64":
        src = source["check"](local, local / "source-manifest.json")
        need(src["source_sha"] == identity["candidateSHA"] and src["source_tree"] == identity["candidateTree"]
             and src["version"] == plan["version"], "Wrong source")
        chart_root, = read(local / "chart/index.json")["manifests"]
        layout = local / "chart/blobs/sha256"
        index = layout / checksum(chart_root["digest"], "sha256:")[7:]
        need(gate["sha"](index) == index.name and index.stat().st_size == chart_root["size"], "Chart OCI")
        layer, = read(index)["layers"]
        need(layer["mediaType"] == "application/vnd.cncf.helm.chart.content.v1.tar+gzip" and
             layer["digest"] == "sha256:" + result["chartSHA256"] and
             gate["sha"](layout / result["chartSHA256"]) == result["chartSHA256"], "Wrong chart layer")
        result.update(sourceOCI=src["source_oci_digest"],
                      sourceSHA256=gate["sha"](local / src["source_archive"]), chartOCI=chart_root["digest"],
                      upstreamSHA256=gate["sha"](local / "upstream.json"))
        need(result["sourceSHA256"] == src["source_archive_sha256"], "Source archive changed")
    need(before == digest(encode(gate["inventory"](local))), "Changed during measurement")
    validate(result, arch, identity, standalone=standalone)
    return result


def join(parts, identity, *, other_clients=None, linux_only=False):
    """Obtain the exact future index digests without transferring a single layer."""
    need(set(parts) == set(CPUS), "Both native producers required")
    first = parts["amd64"]
    for arch in CPUS:
        part = parts[arch]
        validate(part, arch, identity, standalone=other_clients is not None)
        need(part["chartSHA256"] == first["chartSHA256"], "Different chart bytes")
    hashes = {k: v for part in parts.values() for k, v in part["cliAssets"].items()}
    if other_clients is not None:
        need(not set(hashes).intersection(other_clients), "Duplicate ZIP producer")
        hashes.update(other_clients)
    if linux_only:
        need(other_clients == {}, "Linux requires exactly its two native producers")
    files = metadata(hashes, identity, system="linux" if linux_only else None)
    hashes.update({k: digest(v) for k, v in files.items()})
    indexes = {"chart": first["chartOCI"]}
    for name in IMAGES:
        raw = oci["combine"]({arch: parts[arch]["descriptors"][name] for arch in CPUS})
        indexes[name] = "sha256:" + digest(raw)
    return dict(identity, cliAssets=hashes, digests=indexes, chartSHA256=first["chartSHA256"],
                nativeReceipts={a: digest(encode(parts[a])) for a in CPUS},
                **{key: first[key] for key in PRIMARY})


def hold(folder, arch, parts, identity, packet, trusted_read, *, timeout=5400, clock=time.monotonic,
         sleep=time.sleep):
    """Return only a custody receipt. No permission to promote or skip ordinary acceptance."""
    need(0 < timeout <= 5400, "Invalid review window")
    frozen = join(parts, identity)
    need(all(packet[k] == v for k, v in frozen.items()), "Packet differs from native evidence")
    for key in ("manifestSHA256", "bundleIndexSHA256"):
        checksum(packet[key])
    key = digest(encode(packet))
    deadline = clock() + timeout
    while clock() < deadline:
        # The coordinator is responsible for an authenticated protected-main
        # lookup and verification of every ordinary release report.
        decision = trusted_read(key)
        if decision is not None:
            gate["review_check"](decision, key, packet)
            need(decision["packet"] == packet, "Wrong reviewed packet")
            need(measure(folder, arch, identity) == parts[arch], "Local payload changed")
            need(clock() < deadline and trusted_read(key) == decision, "Stale review")
            return dict(arch=arch, packetSHA256=key, nativeReceiptSHA256=frozen["nativeReceipts"][arch])
        sleep(min(20, max(0, deadline - clock())))
    raise TimeoutError("No exact G2 within custody window")


def peer_receipt(arch, identity, run, attempt, get, download, *, timeout=300):
    """Read only this run's unique canonical metadata, while both disks still exist."""
    need(arch in CPUS and run == identity["run"] and attempt == identity["attempt"], "Wrong peer identity")
    name = f"custody-{run}-{attempt}-{arch}"
    receipt = artifact(name, run, get, download, timeout=timeout)
    validate(receipt, arch, identity)
    return receipt


def artifact_page(run, get, deadline):
    # Immediately after an upload the count and items may not agree yet.
    # Discard the entire partial snapshot. Never merge pages or retry bad bytes.
    for attempt in range(6):
        result = get(f"actions/runs/{run}/artifacts?per_page=100&_={time.time_ns()}")
        count, items = result["total_count"], result["artifacts"]
        need(type(count) is int and 0 <= count <= 100 and isinstance(items, list)
             and len(items) <= 100, "Invalid artifact listing")
        if count == len(items):
            return items
        print("Discarded inconsistent artifact listing", count, len(items), flush=True)
        delay = min(2 ** attempt, 8)
        if attempt == 5 or time.monotonic() + delay >= deadline:
            break
        time.sleep(delay)
    raise ValueError("Incomplete artifact list")


def artifact(name, run, get, download, *, timeout, check_wait=None):
    import io
    import json
    import zipfile

    end = time.monotonic() + timeout
    previous = None
    while time.monotonic() < end:
        # A name-filtered miss can remain cached after the peer finishes uploading.
        # Fetch a fresh bounded run listing. Never accept a partial or ambiguous page.
        items = artifact_page(run, get, end)
        matches = [a for a in items if a["name"] == name]
        counts = (len(items), len(matches))
        if previous != counts:
            print("Metadata artifacts", counts[0], "exact peer matches", counts[1], flush=True)
            previous = counts
        if matches:
            need(len(matches) == 1, "Duplicate metadata artifact")
            item, = matches
            need(not item["expired"] and
                 item["workflow_run"]["id"] == run and 0 < item["size_in_bytes"] <= 131072, "Wrong artifact")
            raw = download("actions/artifacts/" + gate["run_id"](item["id"]) + "/zip")
            need(len(raw) == item["size_in_bytes"] and item["digest"] == "sha256:" + digest(raw),
                 "Changed metadata artifact")
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entry, = archive.infolist()
                need(entry.filename == "receipt.json" and entry.file_size <= 65536, "Unexpected metadata member")
                body = archive.read(entry)
            receipt = json.loads(body)
            need(encode(receipt) == body, "Noncanonical receipt")
            return receipt
        if check_wait:
            check_wait()
        time.sleep(min(60, max(0, end - time.monotonic())))
    raise TimeoutError("No native peer receipt")
