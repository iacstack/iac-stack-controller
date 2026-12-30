# SPDX-License-Identifier: Apache-2.0
"""Hosted v0.8.7 coordinator. No PR event may stage, approve or publish."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

import custody as k
import native_client
import sealed

g, root = k.gate, k.ROOT
need, encode, sha, write = k.need, k.encode, g["sha"], g["write"]
shared = runpy.run_path(str(root / ".github/ci/hosted-distribution.py"))
release = shared["delivery"]
VERSION, PREVIOUS = "v0.8.7", "v0.8.5"
SCOPE = f"licensing/release-scopes/{VERSION}.json"
PATH = ".github/workflows/hosted-distribution.yml"
PROMOTE = ".github/workflows/hosted-promotion.yml"
PHASES = ("linux", "windows", "darwin")
PHASE = os.environ.get("DELIVERY_PHASE", "linux")
RUNNERS = {"linux": ("ubuntu-24.04", "ubuntu-24.04-arm"),
           "windows": ("windows-2025", "windows-11-arm"),
           "darwin": ("macos-15-intel", "macos-15")}


def targets(phase):
    need(phase in PHASES, "Unexpected delivery phase")
    return [phase + "/" + arch for arch in ("amd64", "arm64")]


CLIENTS = targets(PHASE)
CHART = "iacstack-controller-0.8.7.tgz"
SOURCE = "linux/amd64"
BASE = Path(os.environ.get("RUNNER_TEMP", ".")).resolve() / "distribution"
LOCAL = BASE / "stage"
TARGET = os.environ.get("TARGET")
UPSTREAM = "upstream-source-verification.json"


def hash_json(value):
    return k.digest(encode(value))


def require_context(action):
    env = os.environ
    job = "native" if action == "stage" else action
    path = PATH if action in ("select", "stage", "review") else PROMOTE
    need(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_JOB"] == job and
         env["GITHUB_REPOSITORY"] == g["REPO"] and env["GITHUB_REF"] == "refs/heads/main" and
         env["GITHUB_REF_PROTECTED"] == "true" and env["GITHUB_WORKFLOW_SHA"] == env["GITHUB_SHA"] and
         env["GITHUB_WORKFLOW_REF"] == g["REPO"] + "/" + path + "@refs/heads/main" and
         env["GITHUB_RUN_ATTEMPT"] == "1" and env["VERSION"] == VERSION, "Protected first attempt required")
    need((action != "append" or PHASE != "linux") and
         (action not in ("source", "source-export", "publish") or PHASE == "linux"), "Wrong phase")
    if job == "native":
        need(TARGET in CLIENTS and TARGET == native_client.host(), "Wrong host")


def deployment_guard():
    # Refuse implicit creation of an unrestricted deployment environment.
    path = "environments/controller-release"
    env = g["gh"](path)
    need(env["name"] == "controller-release" and env["deployment_branch_policy"] ==
         dict(protected_branches=False, custom_branch_policies=True), "Missing deployment restrictions")
    policies = g["gh"](path + "/deployment-branch-policies")
    rule, = policies["branch_policies"]
    need(policies["total_count"] == 1 and rule["name"] == "main" and rule["type"] == "branch"
         and g["gh"]("branches/main")["protected"] is True, "Expected protected main only")


def select(promote=False):
    import reconcile
    deployment_guard()
    scope, control, scope_hash = g["trusted_main"](SCOPE)
    git = lambda *args: g["git"](root, *args)
    need(control == os.environ["GITHUB_SHA"] == git("rev-parse", "HEAD") and
         g["gh"]("branches/main")["protected"] and scope.get("publicationOrder") == list(PHASES),
         "Protected phased G1 required")
    candidate = {key: scope[key] for key in k.SOURCE}
    revision = candidate["candidateSHA"]
    need(g["SHA"].fullmatch(revision) and git("rev-parse", revision + "^{tree}") == candidate["candidateTree"],
         "Wrong candidate tree")
    git("merge-base", "--is-ancestor", revision, control)
    build_id = int(os.environ["GITHUB_RUN_ID"])
    producer = control
    if promote:
        key = k.checksum(os.environ["PACKET"])
        review_path = f"licensing/artifact-reviews/{VERSION}-{key}.json"
        record = k.read(root / review_path)
        data = record["packet"]
        need(hash_json(data) == key and data["phase"] == PHASE, "Wrong review")
        g["review_check"](record, key, data)
        producer, build_id = data["controlPlaneSHA"], data["run"]
        need(g["SHA"].fullmatch(producer) and build_id != int(os.environ["GITHUB_RUN_ID"]),
             "Wrong producer")
        git("merge-base", "--is-ancestor", producer, control)
        need(git("diff", "--name-only", "--no-renames", producer, control) == review_path,
             "Unexpected main movement")
        check_build(data)
    # Pin the scope on the previous integrated source before accepting its successor.
    old_scope = subprocess.check_output(["git", "show", revision + ":" + SCOPE], cwd=root)
    need(k.digest(old_scope) == "4194d245ae931dcdc84b86df4932478896824c4cf9000c71dd98d4fc71404444",
         "Unexpected prior scope")
    delta = git("diff", "--name-only", "--no-renames", revision, producer).splitlines()
    g["scope_check"](scope, VERSION, candidate)
    need(set(scope["cliPlatforms"]) == {t for system in PHASES for t in targets(system)}, "Wrong total scope")
    decision = reconcile.verify()
    need(scope["sourceDecisionSHA256"] == hash_json(decision) and
         len(scope["qualification"]) == 4 and all(case["event"] == "push" and
         case["jobName"] in decision["jobs"] for case in scope["qualification"]) and
         len(scope["acceptance"]) == 6 and scope.get("securityTargets", ["controller"]) == ["controller"] and
         set(scope["images"]) == set(k.IMAGES), "Unbound G1")
    # Restrict reuse to the reviewed delivery delta. No product/test-suite drift.
    changed = git("diff", "--name-only", "--no-renames", "-z", reconcile.SHA, revision).split("\0")
    allowed = (root / "tools/delivery/087-delivery-paths.txt").read_text().splitlines()
    need(set(filter(None, changed)) == set(allowed), "Review changed inputs")
    ci = g["gh"]("actions/runs/" + g["run_id"](scope["productCI"]))
    need(ci["path"] == ".github/workflows/validate.yml" and ci["conclusion"] == "success" and
         ci["repository"]["full_name"] == ci["head_repository"]["full_name"] == g["REPO"] and
         ci["event"] == "pull_request" and
         g["gh"]("git/commits/" + ci["head_sha"])["tree"]["sha"] == candidate["candidateTree"],
         "Missing CI on integrated candidate")
    jobs = g["gh"](f"actions/runs/{ci['id']}/attempts/{ci['run_attempt']}/jobs?per_page=100")
    passed = {job["name"] for job in jobs["jobs"] if job["conclusion"] == "success"}
    need({"CI gate", "controller", "contract", "helm", "documentation / build", "security / CodeQL / Go",
          "security / govulncheck / Go", "security / Trivy / controller", "smoke / Kind / tofu / smoke",
          "images / indexes"} <= passed, "Incomplete CI")
    doc = scope["documentation"]
    need(doc["candidateSHA"] == revision and doc["status"] == "PASS" and doc["languages"] == ["en", "pt-br"]
         and doc["upgradeReviewed"] is True and doc["contractReviewed"] is True, "Document review required")
    identity = dict(candidate, controlPlaneSHA=producer, version=VERSION, previousVersion=PREVIOUS,
                    run=build_id, attempt=1, scopeSHA256=scope_hash,
                    qualificationSHA256=hash_json(decision), documentationSHA256=k.checksum(doc["reportSHA256"]))
    k.binding(identity)
    prior = previous_phases(identity, delta, git)
    if promote:
        need(all(data[name] == value for name, value in identity.items()) and
             data["legalSHA256"] == hash_json(g["legal_inputs"](root)) and
             data.get("prior", {}) == prior and approved(data, 1) == control, "Different build")
    matrix = [dict(runner=runner, target=t, key=t.replace("/", "-"), cpu=t.split("/")[1])
              for runner, t in zip(RUNNERS[PHASE], CLIENTS)]
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        if not promote:
            print("recipient=" + sealed.recipient(os.environ["RECIPIENT"]), file=out)
        print("matrix=" + encode(dict(include=matrix)).decode().strip(), file=out)
        print("prior=" + encode(prior).decode().strip(), file=out)
        print("legal=" + hash_json(g["legal_inputs"](root)), file=out)
        print("identity=" + encode(identity).decode().strip(), file=out)
        print("candidate=" + revision, file=out)


def transport_files(local, target, source=False):
    files = {"kubectl-plugin"}
    if target.startswith("linux/"):
        files.update(k.IMAGES)
        files.update(t + "-inventory.json" for t in k.IMAGES)
        files.add("producer.json")
    if target == SOURCE:
        files.update((CHART, "chart"))
    if source:
        need(target == SOURCE, "Wrong source owner")
        files = {"source-manifest.json", "source-oci", k.source["metadata"](local / "source-manifest.json")["source_archive"]}
    return files


def index(local, files):
    rows = [row for row in g["inventory"](local) if row["path"].split("/")[0] in files]
    need({row["path"].split("/")[0] for row in rows} == files, "Incomplete transport")
    return hash_json(rows)


def measure(local, identity, target):
    report = k.read(local / "cli.json")
    need(report == native_client.install(local, identity, target), "Changed native ZIP")
    row = dict(identity=identity, client=report, transport=index(local, transport_files(local, target)))
    if target.startswith("linux/"):
        row.update(native=k.measure(local, target.split("/")[1], identity, standalone=True),
                   upstream=k.read(local / "upstream.json"))
    if target == SOURCE:
        row["sourceTransport"] = index(local, transport_files(local, target, True))
    validate(row, identity, target)
    return row


def validate(row, identity, target):
    system, cpu = target.split("/")
    fields = {"client", "identity", "transport"}
    if system == "linux":
        fields.update(("native", "upstream"))
    if target == SOURCE:
        fields.add("sourceTransport")
        k.checksum(row["sourceTransport"])
    need(set(row) == fields and row["identity"] == identity and target in CLIENTS, "Mixed release")
    k.checksum(row["transport"])
    client = dict(platform=target, version=VERSION, candidateSHA=identity["candidateSHA"], status="PASS",
                  assetSHA256=k.checksum(row["client"]["assetSHA256"]), cleanInstall=True,
                  pluginDiscovered=True, helpVerified=True, versionVerified=True)
    need(encode(client) == encode(row["client"]), "Incomplete CLI acceptance")
    if system != "linux":
        return
    native = row["native"]
    k.validate(native, cpu, identity, standalone=True)
    name = g["plugin"]["filename"](VERSION, target)
    need(native["cliAssets"][name] == client["assetSHA256"], "Different native archive")
    up = row["upstream"]
    k.checksum(up["runnerCLI"])
    need(hash_json(up) == native.get("upstreamSHA256", hash_json(up)), "Source evidence changed")
    need(set(up) == ({"images", "runnerCLI", "payload", "archive"} if target == SOURCE else {"images", "runnerCLI"}),
         "Unexpected upstream metadata")
    if target == SOURCE:
        need(up["archive"] == "iac-stack-controller_" + identity["candidateSHA"] + "_source.tar.gz",
             "Unexpected source name")
        payload = up["payload"]
        need(set(payload) == {"bytes", "files", "indexSHA256"} and
             all(type(payload[f]) is int and payload[f] > 0 for f in ("bytes", "files")), "Invalid payload")
        k.checksum(payload["indexSHA256"])
    need(set(up["images"]) == {cpu + "/" + name for name in k.IMAGES}, "Incomplete source evidence")
    for record in up["images"].values():
        need(set(record) == {"config", "inventorySHA256", "nativeIndex", "installedPackages"} and
             type(record["installedPackages"]) is int and record["installedPackages"] > 0, "Invalid inventory")
        k.checksum(record["inventorySHA256"])
        for key in ("config", "nativeIndex"):
            k.checksum(record[key], "sha256:")


def packet(rows, identity):
    need(set(rows) == set(CLIENTS), "Missing native producer")
    for target, row in rows.items():
        validate(row, identity, target)
    if PHASE != "linux":
        return additional_packet(rows, identity)
    parts = {cpu: rows["linux/" + cpu]["native"] for cpu in k.CPUS}
    data = k.join(parts, identity, other_clients={}, linux_only=True)
    src = rows[SOURCE]["upstream"]
    payload = src["payload"]
    manifest = dict(version=VERSION, source_sha=identity["candidateSHA"], source_tree=identity["candidateTree"],
                    control_plane_sha=identity["controlPlaneSHA"], kind_run_id="52619877286",
                    chart_archive_sha256=data["chartSHA256"], digests=data["digests"], source_archive=src["archive"],
                    source_archive_sha256=data["sourceSHA256"], source_oci_digest=data["sourceOCI"])
    binding = dict(sourceIndexSHA256=payload["indexSHA256"], sourceArchiveSHA256=data["sourceSHA256"],
                   digests=data["digests"], chartArchiveSHA256=data["chartSHA256"], version=VERSION,
                   sourceSHA=identity["candidateSHA"], sourceTree=identity["candidateTree"])
    producer = dict(scopeSHA256=identity["scopeSHA256"], producerRunID=identity["run"], producerAttempt=1)
    images = {name: rec for cpu in k.CPUS for name, rec in rows["linux/" + cpu]["upstream"]["images"].items()}
    verification = dict(schema=2, binding=binding, payload=payload, images=images, producer=producer)
    manifest["upstream_sources"] = dict(file=UPSTREAM, source_index_sha256=payload["indexSHA256"],
                                        sha256=k.digest(json.dumps(verification, sort_keys=True, indent=2).encode()))
    g["manifest_check"](manifest, VERSION, identity)
    inventory = {name: row["transport"] for name, row in rows.items()}
    inventory["source"] = rows[SOURCE]["sourceTransport"]
    return dict(data, manifest=manifest, manifestSHA256=hash_json(manifest), bundleIndexSHA256=hash_json(inventory),
                transports=inventory, receipts=rows, legalSHA256=k.checksum(os.environ["LEGAL"]),
                phase=PHASE, channel="Latest", originalCoverage="failure", sourceRun=52619877286)


def context(promote=False):
    identity = json.loads(os.environ["IDENTITY"])
    k.binding(identity)
    need(identity["version"] == VERSION and identity["previousVersion"] == PREVIOUS and
         identity["attempt"] == 1 and
         (promote or (identity["controlPlaneSHA"] == os.environ["GITHUB_SHA"] and
                      identity["run"] == int(os.environ["GITHUB_RUN_ID"]))) and
         all(g["source_id"](root)[key] == identity[key] for key in k.SOURCE), "Wrong checkout or run")
    return identity


def check_build(data):
    run = g["gh"]("actions/runs/" + g["run_id"](data["run"]))
    need(run["event"] == "workflow_dispatch" and run["path"] == PATH and run["run_attempt"] == 1
         and run["head_branch"] == "main" and run["head_sha"] == data["controlPlaneSHA"]
         and run["repository"]["full_name"] == run["head_repository"]["full_name"] == g["REPO"]
         and run["conclusion"] == "success", "Untrusted build")


def envelope(identity):
    run = identity["run"]
    rows, custody = {}, {}
    for target in CLIENTS:
        name = f"metadata-{run}-1-" + target.replace("/", "-")
        receipt = k.artifact(name, run, g["gh"], g["github_read"], timeout=180)
        rows[target] = receipt["row"]
        labels = {target.replace("/", "-")}
        if target == SOURCE:
            labels.add("source")
        need(set(receipt) == {"row", "sealed"} and set(receipt["sealed"]) == labels, "Missing envelope")
        for label in labels:
            custody[label] = dict(sha256=k.checksum(receipt["sealed"][label]))
    items = k.artifact_page(run, g["gh"], time.monotonic()+60)
    for label, entry in custody.items():
        item, = [a for a in items if a["name"] == f"sealed-{run}-1-{label}"]
        need(not item["expired"] and item["workflow_run"]["id"] == run and
             item["workflow_run"]["head_sha"] == identity["controlPlaneSHA"] and
             0 < item["size_in_bytes"] <= 8 * 1024**3, "Stale envelope")
        k.checksum(item["digest"], "sha256:")
        entry.update({key: item[key] for key in ("id", "size_in_bytes", "digest", "expires_at")})
    return dict(packet(rows, identity), custody=custody)


def approved(data, timeout):
    key = hash_json(data)
    path = f"licensing/artifact-reviews/{VERSION}-{key}.json"
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        head = g["gh"]("git/ref/heads/main")["object"]["sha"]
        if head != data["controlPlaneSHA"]:
            diff = g["gh"]("compare/" + data["controlPlaneSHA"] + "..." + head)
            need(diff["status"] == "ahead" and len(diff["files"]) == 1 and
                 diff["files"][0]["filename"] == path and diff["files"][0]["status"] == "added",
                 "Unexpected main movement")
            record, revision, _ = g["trusted_main"](path)
            need(revision == head and record["packet"] == data and g["gh"]("branches/main")["protected"],
                 "Untrusted approval")
            g["review_check"](record, key, data)
            need(isinstance(record["releaseNotes"], str) and VERSION in record["releaseNotes"] and
                 data["candidateSHA"] in record["releaseNotes"], "Missing reviewed release notes")
            if os.environ["GITHUB_JOB"] in ("publish", "append") and not (BASE / "approved-review.json").exists():
                BASE.mkdir(exist_ok=True)
                write(BASE / "approved-review.json", record)
            return head
        break
    raise TimeoutError("No protected G2")


def stage(identity):
    BASE.mkdir(mode=0o700)
    target = TARGET
    native_client.build(LOCAL, identity, target)
    if target.startswith("linux/"):
        import stage_native
        stage_native.build(LOCAL, identity, target.split("/")[1])
    row = measure(LOCAL, identity, target)
    hashes = {}
    for source in ([True, False] if target == SOURCE else [False]):
        label = "source" if source else target.replace("/", "-")
        hashes[label] = sealed.seal(LOCAL, transport_files(LOCAL, target, source),
                                    BASE / (label + ".age"), os.environ["RECIPIENT"])
    need(measure(LOCAL, identity, target) == row, "Changed stage")
    write(BASE / "receipt.json", dict(row=row, sealed=hashes))


def review(identity):
    BASE.mkdir(mode=0o700)
    data = envelope(identity)
    write(BASE / "receipt.json", data)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
        print("## Review packet", hash_json(data), "\n\n```json\n" + encode(data).decode() + "```", file=out)


def download(identity, label, path, timeout):
    # Use only data restored in this job from the exact reviewed build.
    src = BASE / "restored" / label
    path.parent.mkdir(parents=True, exist_ok=True)
    src.rename(path)
    return hash_json(g["inventory"](path))


def authorize_transport(identity, timeout):
    secret = os.environ.pop("CUSTODY_IDENTITY")
    deployment_guard()
    check_build(identity)
    data = envelope(identity)
    run = identity["run"]
    original = k.artifact(f"review-{run}-1", run, g["gh"], g["github_read"], timeout=120)
    need(encode(original) == encode(data) and hash_json(data) == os.environ["PACKET"]
         and hash_json(g["legal_inputs"](root)) == data["legalSHA256"] and
         approved(data, 1) == os.environ["GITHUB_SHA"], "Missing exact protected review")
    restored = BASE / "restored"
    restored.mkdir(parents=True, mode=0o700)
    for target, expected in data["transports"].items():
        label = target.replace("/", "-")
        item = data["custody"][label]
        encrypted = sealed.fetch(item, restored, label, item["sha256"])
        sealed.restore(encrypted, restored / label, secret, expected)
        encrypted.unlink()
    deployment_guard()
    need(approved(data, 1) == os.environ["GITHUB_SHA"], "Changed approval")
    bundle = BASE / "bundle"
    if PHASE != "linux":
        bundle.mkdir(mode=0o700)
        return data, bundle
    need(download(identity, "source", bundle, 1800) == data["transports"]["source"], "Wrong approved source")
    write(bundle / "manifest.json", data["manifest"])
    k.source["check"](bundle, bundle / "manifest.json")
    return data, bundle


def publish_source(identity):
    data, bundle = authorize_transport(identity, 7200)
    need(not g["git"](root, "ls-remote", "--tags", "https://github.com/" + g["REPO"], "refs/tags/" + VERSION),
         "Release tag appeared")
    with tempfile.TemporaryDirectory() as tmp:
        auth = Path(tmp) / "registry.json"
        auth.write_text('{"auths":{}}')
        env = dict(os.environ, DOCKER_CONFIG=tmp, ORAS_REGISTRY_CONFIG=str(auth))
        flags = ["--registry-config", str(auth)]
        subprocess.run(["oras", "login", *flags, "ghcr.io", "--username", env["GITHUB_ACTOR"], "--password-stdin"],
                       input=env["GH_TOKEN"].encode(), check=True, capture_output=True)
        approved(data, 60)
        k.source["copy_source"](bundle, data["manifest"], "iacstack", flags, env)
    proof = k.source["verify"](bundle / "manifest.json", "iacstack")
    need(proof["sha256"] == data["sourceSHA256"], "Anonymous source mismatch")


def assemble(data, bundle):
    cli = g["plugin"]
    assets = bundle / "kubectl-plugin"
    assets.mkdir()
    native = BASE / "native"
    for target in CLIENTS:
        system, cpu = target.split("/")
        folder = native / cpu if system == "linux" else BASE / target
        need(download(data, target.replace("/", "-"), folder, 600) == data["transports"][target],
             "Transport drift")
        name = cli["filename"](VERSION, target)
        path = folder / "kubectl-plugin" / name
        cli["verify_archive"](path, data, target, data["run"], data["attempt"])
        need(sha(path) == data["cliAssets"][name], "Different approved ZIP")
        path.rename(assets / name)
        if system == "linux":
            dest = bundle / "native" / cpu
            dest.mkdir(parents=True)
            for item in ["producer.json"] + [target + "-inventory.json" for target in k.IMAGES]:
                (folder / item).rename(dest / item)
    for name, raw in k.metadata({p.name: sha(p) for p in assets.iterdir()}, {key: data[key] for key in k.BINDING}, system="linux").items():
        (assets / name).write_bytes(raw)
    for name in ("chart", CHART):
        (native / "amd64" / name).rename(bundle / name)
    subprocess.run(["bash", ".github/ci/check-native-chart.sh", bundle / CHART, VERSION], check=True)
    subprocess.run([sys.executable, "-B", ".github/ci/native-oci.py", "assemble", native, bundle],
                   env=dict(os.environ, GITHUB_SHA=data["candidateSHA"]), check=True)
    subprocess.run([sys.executable, "-B", "scripts/verify-upstream-source-artifacts.py", "verify",
                    "--bundle", bundle], check=True, stdout=subprocess.DEVNULL)
    need(sha(bundle / UPSTREAM) == data["manifest"]["upstream_sources"]["sha256"], "Source binding drift")
    subprocess.run(["bash", ".github/ci/release-bundle.sh", "check"], check=True,
                   env=dict(os.environ, BUNDLE=str(bundle)))
    manifest, actual = shared["verify"](bundle, dict(data, cliPlatforms=CLIENTS))
    need(actual == data["cliAssets"] and manifest == data["manifest"] and
         sha(bundle / "manifest.json") == data["manifestSHA256"], "Unreviewed bytes")
    write(BASE / "bundle-index.json", shared["index"](bundle))


def publish(identity):
    from types import SimpleNamespace
    import urllib.request
    data, bundle = authorize_transport(identity, 600)
    assemble(data, bundle)
    head = approved(data, 60)
    need(g["gh"]("releases/latest")["tag_name"] == PREVIOUS, "Latest moved")
    args = SimpleNamespace(private=BASE, candidate=root, version=VERSION)
    g["transfer_verified"](args, identity["candidateSHA"], data["manifestSHA256"], sha(BASE / "bundle-index.json"))
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH=os.environ["PATH"], HOME=tmp, DOCKER_CONFIG=tmp)
        subprocess.run(["helm", "pull", "oci://ghcr.io/iacstack/charts/iacstack-controller",
                        "--version", VERSION[1:], "--destination", tmp], check=True, env=env)
        need(sha(Path(tmp) / CHART) == data["chartSHA256"], "Anonymous chart differs")
        subprocess.run(["bash", ".github/ci/check-native-chart.sh", Path(tmp) / CHART, VERSION], env=env, check=True)
    subprocess.run([sys.executable, "-B", ".github/ci/verify-native-pulls.py", BASE, bundle / "manifest.json",
                    "--hosted"], check=True)
    assets = data["cliAssets"]
    ticket = release["create_draft"](VERSION, hash_json(data), data, head, assets)
    release["upload_plugins"](ticket, bundle / "kubectl-plugin", assets)
    release["verify_assets"](release["draft"](ticket)["assets"], assets)
    need(approved(data, 60) == head and g["gh"]("releases/latest")["tag_name"] == PREVIOUS, "Changed review")
    record = k.read(BASE / "approved-review.json")
    item = release["api"]("releases/" + str(ticket["draftID"]), "PATCH",
                          dict(draft=False, prerelease=False, make_latest="true", body=record["releaseNotes"]))
    need(g["gh"]("releases/latest")["id"] == item["id"] and
         g["gh"]("commits/" + VERSION)["sha"] == data["candidateSHA"], "Tag or Latest mismatch")
    release["verify_assets"](item["assets"], assets)
    for asset in item["assets"]:
        url = "https://github.com/" + g["REPO"] + "/releases/download/" + VERSION + "/" + asset["name"]
        with urllib.request.urlopen(url, timeout=120) as response:
            need(k.digest(response.read()) == assets[asset["name"]], "Anonymous asset mismatch")
    print("Verified Latest", item["id"], hash_json(data))


def phase_assets(system, identity, zips):
    metadata = k.metadata(zips, identity, system=system)
    return {**zips, **{name: k.digest(body) for name, body in metadata.items()}}


def current_release(candidate, existing, release_id=None):
    item = g["gh"]("releases/latest")
    need(item["tag_name"] == VERSION and not item["draft"] and not item["prerelease"] and
         item["immutable"] is False and (release_id is None or item["id"] == release_id)
         and g["gh"]("commits/" + VERSION)["sha"] == candidate, "Expected mutable reviewed release")
    release["verify_assets"](item["assets"], existing)
    return item["id"]


def previous_phases(identity, delta, git):
    """Accept only successive protected approvals for this exact release and scope."""
    need(SCOPE in delta and len(delta) == 1 + PHASES.index(PHASE), "Unexpected control delta")
    if PHASE == "linux":
        need(g["gh"]("releases/latest")["tag_name"] == PREVIOUS and not git("tag", "--list", VERSION),
             "Changed release base")
        return {}
    records = {}
    for path in set(delta) - {SCOPE}:
        need(path.startswith("licensing/artifact-reviews/" + VERSION + "-"), "Unexpected control file")
        record = k.read(root / path)
        packet = record["packet"]
        key = hash_json(packet)
        need(path == f"licensing/artifact-reviews/{VERSION}-{key}.json", "Wrong approval path")
        g["review_check"](record, key, packet)
        system = packet["phase"]
        need(system in PHASES[:PHASES.index(PHASE)] and system not in records, "Unexpected prior phase")
        need(all(packet[name] == identity[name] for name in k.BINDING - {"controlPlaneSHA", "run"})
             and packet["legalSHA256"] == hash_json(g["legal_inputs"](root)), "Stale prior review")
        check_build(packet)
        # A successful build alone cannot establish publication.
        promotions = g["gh"]("actions/workflows/hosted-promotion.yml/runs?branch=main&event=workflow_dispatch&status=success&per_page=100")
        need(any(r["path"] == PROMOTE and r["run_attempt"] == 1 and r["head_branch"] == "main"
                 and r["event"] == "workflow_dispatch" and r["conclusion"] == "success"
                 and r["display_title"] == "Promote " + key and
                 git("rev-parse", r["head_sha"] + ":" + path) == git("rev-parse", "HEAD:" + path)
                 for r in promotions["workflow_runs"]), "Missing prior promotion")
        records[system] = packet
    baseline = records["linux"]
    manifest = baseline["manifest"]
    g["manifest_check"](manifest, VERSION, identity)
    need(hash_json(manifest) == baseline["manifestSHA256"], "Changed Linux manifest")
    prior = dict(assets={}, packets=[], manifest=manifest)
    for system in PHASES[:PHASES.index(PHASE)]:
        packet = records[system]
        if system != "linux":
            need(packet["prior"] == prior and packet["manifest"] == manifest, "Broken approval chain")
        zips = {g["plugin"]["filename"](VERSION, target): packet["receipts"][target]["client"]["assetSHA256"]
                for target in targets(system)}
        expected = phase_assets(system, {name: packet[name] for name in k.BINDING}, zips)
        need(expected == packet["cliAssets"] and not set(expected).intersection(prior["assets"]),
             "Inconsistent prior assets")
        prior["assets"].update(expected)
        prior["packets"].append(hash_json(packet))
        if system == "linux":
            prior["releaseID"] = g["gh"]("releases/latest")["id"]
    current_release(identity["candidateSHA"], prior["assets"], prior["releaseID"])
    return prior


def additional_packet(rows, identity):
    prior = json.loads(os.environ["PRIOR"])
    need(PHASE in ("windows", "darwin") and len(prior["packets"]) == PHASES.index(PHASE),
         "Missing earlier approval")
    zips = {g["plugin"]["filename"](VERSION, t): row["client"]["assetSHA256"] for t, row in rows.items()}
    assets = phase_assets(PHASE, identity, zips)
    need(not set(assets).intersection(prior["assets"]), "Asset already exists")
    transports = {t: row["transport"] for t, row in rows.items()}
    return dict(identity, phase=PHASE, prior=prior, manifest=prior["manifest"],
                manifestSHA256=hash_json(prior["manifest"]), bundleIndexSHA256=hash_json(transports),
                receipts=rows, transports=transports, cliAssets=assets, legalSHA256=k.checksum(os.environ["LEGAL"]),
                channel="append-only", originalCoverage="failure", sourceRun=52619877286)


def append_clients(identity):
    """Append distinct assets after a separate G2. Never edit a tag, draft, index or earlier file."""
    import urllib.request
    data, bundle = authorize_transport(identity, 600)
    prior = data["prior"]
    expected = dict(prior["assets"])
    rid = prior["releaseID"]
    current_release(identity["candidateSHA"], expected, rid)
    write(bundle / "manifest.json", data["manifest"])
    proof = k.source["verify"](bundle / "manifest.json", "iacstack")
    need(proof["sha256"] == data["manifest"]["source_archive_sha256"], "Anonymous source mismatch")
    zips = {}
    for target in CLIENTS:
        folder = BASE / target
        need(download(identity, target.replace("/", "-"), folder, 600) == data["transports"][target],
             "Transport changed")
        name = g["plugin"]["filename"](VERSION, target)
        path = folder / "kubectl-plugin" / name
        g["plugin"]["verify_archive"](path, identity, target, identity["run"], identity["attempt"])
        zips[name] = sha(path)
        path.rename(bundle / name)
    need(phase_assets(PHASE, identity, zips) == data["cliAssets"], "Wrong ZIP or metadata")
    for name, body in k.metadata(zips, identity, system=PHASE).items():
        with (bundle / name).open("xb") as out:
            out.write(body)
    review = approved(data, 60)
    # Upload both ZIPs first. An interrupted append requires inspection, never replacement.
    for name, digest in data["cliAssets"].items():
        current_release(identity["candidateSHA"], expected, rid)
        path = bundle / name
        need(name not in expected and path.parent == bundle and sha(path) == digest
             and approved(data, 60) == review, "Changed approval or conflicting asset")
        url = f"https://uploads.github.com/repos/{g['REPO']}/releases/{rid}/assets?name={name}"
        item = json.loads(subprocess.check_output(["gh", "api", url, "--method", "POST",
                          "--header", "Content-Type: application/octet-stream", "--input", str(path)],
                          stderr=subprocess.DEVNULL, timeout=600))
        release["verify_assets"]([item], {name: digest})
        expected[name] = digest
    current_release(identity["candidateSHA"], expected, rid)
    for name, digest in expected.items():
        with urllib.request.urlopen(f"https://github.com/{g['REPO']}/releases/download/{VERSION}/{name}",
                                    timeout=120) as response:
            need(k.digest(response.read()) == digest, "Anonymous asset mismatch")
    print("Verified existing release", rid, PHASE, hash_json(data))


def main(action):
    require_context(action)
    if action == "select":
        return select()
    if action == "verify":
        return select(promote=True)
    identity = context(promote=action in ("source", "publish", "append"))
    return {"stage": stage, "review": review, "source": publish_source,
            "publish": publish, "append": append_clients}[action](identity)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception as error:
        # No private reports, signed URLs or raw build output.
        trace = error.__traceback__
        location = "entry"
        while trace:
            filename = Path(trace.tb_frame.f_code.co_filename)
            if filename.name in {"distribution.py", "custody.py", "release-gate.py", "native_client.py", "stage_native.py"}:
                location = f"{filename.name}:{trace.tb_lineno}"
            trace = trace.tb_next
        reasons = {"Incomplete artifact list", "Invalid artifact listing", "Duplicate metadata artifact",
                   "Changed metadata artifact", "Wrong artifact", "Required peer stopped", "Wrong checkout or run",
                   "Wrong peer job identity", "Missing native producer", "No native peer receipt",
                   "No protected G2", "Missing rehash", "Unexpected main movement"}
        reason = str(error) if str(error) in reasons else type(error).__name__
        print("Distribution blocked", sys.argv[1], location, reason, file=sys.stderr)
        raise SystemExit(1)
