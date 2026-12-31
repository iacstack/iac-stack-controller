#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Private transfer to an ephemeral GitHub-hosted release job. No build."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import hashlib

gate = runpy.run_path(str(Path(__file__).with_name("release-gate.py")))
need, read, sha, encode = (gate[x] for x in ("need", "read", "sha", "encode"))
REPO = gate["REPO"]
CONTROL = gate["CONTROL"]
WORKFLOW = ".github/workflows/promote-reviewed.yml"
MAX = 2 * 1024**3
FILES = {
    "acceptance-cli/iacstack", "acceptance-inputs.json", "acceptance.json",
    "bundle-index.json", "producer.json", "qualification.json", "security.json",
    "documentation.json", "review-packet.json"
}


def allowed(name):
    return (name in FILES or re.fullmatch(r"reports/[0-9a-f]{64}", name)
            or (name.startswith("bundle/") and re.fullmatch(r"[\w./+-]+", name)
                and all(part not in ("", ".", "..") for part in name.split("/"))))


def pack(folder, destination):
    # The tarball is already a byte-identical OCI layer. Transfer it once.
    m = read(folder / "bundle/manifest.json")
    archive = folder / "bundle" / m["source_archive"]
    blob = folder / "bundle/source-oci/blobs/sha256" / m["source_archive_sha256"]
    need(archive.parent == folder / "bundle" and sha(archive) == sha(blob) == m["source_archive_sha256"],
         "Source archive and OCI layer must agree")
    paths = [folder / n for n in FILES]
    paths.extend(p for d in ("bundle", "reports") for p in (folder / d).rglob("*")
                 if p.is_file() and p != archive)
    with tarfile.open(destination, "x:", format=tarfile.USTAR_FORMAT) as tar:
        for p in sorted(paths):
            name = p.relative_to(folder).as_posix()
            need(allowed(name) and p.resolve() == p and p.is_file(), "Unexpected transfer member")
            entry = tarfile.TarInfo(name)
            entry.mode, entry.size = 0o600, p.stat().st_size
            with p.open("rb") as src:
                tar.addfile(entry, src)
    need(destination.stat().st_size < MAX - 8 * 1024**2, "Transfer exceeds GitHub asset limit")
    return sha(destination)


def unpack(archive, expected, dest, packet):
    need(archive.stat().st_size < MAX and sha(archive) == expected, "Unapproved transfer bytes")
    dest.mkdir(mode=0o700)
    seen = set()
    with tarfile.open(archive, "r:") as tar:
        for m in tar:
            need(m.isfile() and not m.issparse() and allowed(m.name) and m.name not in seen,
                 "Invalid, linked or repeated member")
            seen.add(m.name)
            path = dest / m.name
            path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
            with tar.extractfile(m) as src, path.open("xb") as f:
                shutil.copyfileobj(src, f)
    need(FILES <= seen and sha(dest / "review-packet.json") == packet, "Wrong G2 packet")
    m = read(dest / "bundle/manifest.json")
    name, digest = m["source_archive"], m["source_archive_sha256"]
    need(re.fullmatch(r"[\w.-]+\.tar\.gz", name) and gate["HASH"].fullmatch(digest),
         "Invalid source archive name")
    source = dest / "bundle/source-oci/blobs/sha256" / digest
    need(sha(source) == digest, "Changed OCI source")
    with source.open("rb") as src, (dest / "bundle" / name).open("xb") as f:
        shutil.copyfileobj(src, f)
    need(gate["inventory"](dest / "bundle") == read(dest / "bundle-index.json")["files"],
         "Restored inventory differs from original bundle")


def api(path, method="GET", data=None):
    cmd = ["gh", "api", "--method", method, "repos/" + REPO + "/" + path]
    if data is not None:
        cmd.extend(["--input", "-"])
    body = subprocess.check_output(cmd, input=encode(data) if data is not None else None,
                                   stderr=subprocess.DEVNULL, timeout=90)
    return json.loads(body) if body else None


def review(version, packet):
    need(gate["VERSION"].fullmatch(version) and "-" not in version and gate["HASH"].fullmatch(packet),
         "Stable version and exact packet required")
    record, head, _ = gate["trusted_main"]("licensing/artifact-reviews/" + version + "-" + packet + ".json")
    data = record["packet"]
    need(gate["digest"](encode(data)) == packet and data["version"] == version, "G2 packet mismatch")
    gate["review_check"](record, packet, data)
    if "handoffSHA256" in record:
        need(gate["HASH"].fullmatch(record["handoffSHA256"]), "Invalid approved transport hash")
    need(gate["git"](CONTROL, "rev-parse", "HEAD") == head, "Control is not the reviewed main")
    gate["integrated_product"](CONTROL, dict(data, packetSHA256=packet,
                               squashIntegration=record.get("squashIntegration")), head)
    return record, head


def crypto(home, *args):
    home.mkdir(mode=0o700, exist_ok=True)
    # GnuPG has no need for the GitHub session or package credentials.
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "GNUPGHOME": str(home)}
    return subprocess.check_output(["gpg", "--batch", "--no-tty", "--no-auto-key-retrieve", *map(str, args)],
                                   env=env, stderr=subprocess.DEVNULL, timeout=480)


def draft(ticket):
    d = api("releases/" + gate["run_id"](ticket["draftID"]))
    need(d["draft"] and d["tag_name"] == ticket["version"] and
         d["target_commitish"] == ticket["candidateSHA"] and d["author"]["login"] == "github-actions[bot]"
         and d["body"] == "Pending approved promotion " + ticket["packet"],
         "Release draft does not match this G2")
    return d


def create_draft(version, packet, record, head, assets=None, *, fresh=False):
    ref = record["candidateSHA"]
    gate["run_id"](int(os.environ["GITHUB_RUN_ID"]))
    # No version tags can exist before publishing the reviewed draft.
    need(not gate["git"](CONTROL, "ls-remote", "--tags", "https://github.com/" + REPO,
                         "refs/tags/" + version), "Version already tagged")
    existing = [d for d in api("releases?per_page=100") if d["tag_name"] == version]
    need(len(existing) <= 1, "Multiple version drafts")
    need(not (fresh and existing), "Inspect the existing release before recovery")
    d = existing[0] if existing else api("releases", "POST", dict(
        tag_name=version, target_commitish=ref, name=version, draft=True,
        body="Pending approved promotion " + packet))
    ticket = dict(runID=int(os.environ["GITHUB_RUN_ID"]), attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
                  draftID=d["id"], version=version, packet=packet, candidateSHA=ref, head=head)
    verify_assets(draft(ticket)["assets"], assets or {}, partial=True)
    return ticket


def verify_assets(items, expected, *, partial=False):
    names = set()
    for item in items:
        name = item["name"]
        need(name in expected and name not in names and item["state"] == "uploaded"
             and item["digest"] == "sha256:" + expected[name],
             "Never publish transfer assets, private reports or unreviewed bytes")
        names.add(name)
    need(partial or names == set(expected), "Incomplete plugin upload")
    return names


def upload_plugins(ticket, folder, assets):
    uploaded = verify_assets(draft(ticket)["assets"], assets, partial=True)
    for name, checksum in assets.items():
        if name in uploaded:
            continue
        path = folder / name
        need(path.parent == folder and sha(path) == checksum, "Staged plugin changed")
        url = f"https://uploads.github.com/repos/{REPO}/releases/{ticket['draftID']}/assets?name={name}"
        item = json.loads(subprocess.check_output(["gh", "api", url, "--method", "POST",
            "--header", "Content-Type: application/octet-stream", "--input", str(path)],
            stderr=subprocess.DEVNULL, timeout=600))
        verify_assets([item], {name: checksum})
    verify_assets(draft(ticket)["assets"], assets)


def open_draft(work, version, packet, record, head):
    ticket = create_draft(version, packet, record, head)
    home = work / "keys"
    crypto(home, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-generate-key",
           "Release job " + str(ticket["runID"]), "rsa3072", "encr", "1d")
    ticket["key"] = crypto(home, "--armor", "--export").decode()
    gate["write"](work / "ticket.json", ticket)


def send(archive, ticket, record, head):
    run_id = gate["run_id"](ticket["runID"])
    actual = api("actions/runs/" + run_id)
    need(actual["path"].split("@")[0] == WORKFLOW and actual["head_branch"] == "main"
         and actual["head_sha"] == head == ticket["head"] and actual["event"] == "workflow_dispatch"
         and actual["repository"]["full_name"] == actual["head_repository"]["full_name"] == REPO
         and actual["run_attempt"] == ticket["attempt"] and actual["status"] == "in_progress",
         "Not an active reviewed release job")
    need(not draft(ticket)["assets"] and ticket["packet"] == record["packetSHA256"]
         and ticket["candidateSHA"] == record["candidateSHA"] and ticket["version"] == record["version"]
         and sha(archive) == record["handoffSHA256"], "Invalid draft, selection or handoff")
    # Only accept the public key from this exact run's GitHub artifact.
    with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
        base = Path(tmp)
        subprocess.run(["gh", "run", "download", run_id, "-R", REPO, "--name",
                        "recipient-" + str(ticket["attempt"]), "-D", str(base)], check=True)
        need(read(base / "ticket.json") == ticket, "Untrusted recipient")
        key, out = base / "recipient.asc", base / "payload.gpg"
        key.write_text(ticket["key"])
        crypto(base / "keys", "--compress-algo", "none", "--recipient-file", key,
               "--output", out, "--encrypt", archive)
        need(out.stat().st_size < MAX, "Encrypted asset too large")
        # Only repository contents permission; no registry credential on the sender.
        path = "https://uploads.github.com/repos/" + REPO + "/releases/" + str(ticket["draftID"])
        path += "/assets?name=payload-" + run_id + "-" + str(ticket["attempt"]) + ".gpg"
        res = json.loads(subprocess.check_output(["gh", "api", path, "--method", "POST",
                        "--header", "Content-Type: application/octet-stream", "--input", str(out)],
                        stderr=subprocess.DEVNULL, timeout=900))
        need(res["state"] == "uploaded" and res["digest"] == "sha256:" + sha(out), "Asset mismatch")
        print("Encrypted delivery confirmed for job", run_id)



def payload(ticket):
    return "payload-" + gate["run_id"](ticket["runID"]) + "-" + gate["run_id"](ticket["attempt"]) + ".gpg"


def receive(work, ticket, record):
    until = time.monotonic() + 30 * 60
    name = payload(ticket)
    while time.monotonic() < until:
        assets = draft(ticket)["assets"]
        need(all(a["name"] == name for a in assets), "Unexpected draft assets")
        if len(assets) == 1 and assets[0]["state"] == "uploaded":
            break
        time.sleep(20)
    else:
        raise ValueError("Delivery expired; retain original private package")
    item, encrypted, archive = assets[0], work / "payload.gpg", work / "handoff.tar"
    need(0 < item["size"] < MAX, "Invalid asset length")
    path = "releases/assets/" + gate["run_id"](item["id"])
    with encrypted.open("xb") as dst:
        subprocess.run(["gh", "api", "repos/" + REPO + "/" + path,
                        "-H", "Accept: application/octet-stream"], stdout=dst, check=True, timeout=600)
    need("sha256:" + sha(encrypted) == item["digest"], "Encrypted asset changed")
    api(path, "DELETE")
    need(not draft(ticket)["assets"], "Unexpected remaining assets")
    crypto(work / "keys", "--max-output", str(MAX), "--output", archive, "--decrypt", encrypted)
    unpack(archive, record["handoffSHA256"], work / "private", ticket["packet"])
    archive.unlink()
    encrypted.unlink()
    print("Restored exact G2 bundle and private evidence; draft is empty")


def cleanup(work):
    if not (work / "ticket.json").exists():
        return
    ticket = read(work / "ticket.json")
    need(str(ticket["runID"]) == os.environ["GITHUB_RUN_ID"] and
         str(ticket["attempt"]) == os.environ["GITHUB_RUN_ATTEMPT"], "Wrong cleanup target")
    for item in draft(ticket)["assets"]:
        if item["name"] == payload(ticket):
            api("releases/assets/" + gate["run_id"](item["id"]), "DELETE")
    need(not draft(ticket)["assets"], "Release must have an empty draft")


def notes(record, packet):
    data, version = record["packet"], record["version"]
    changelog = (CONTROL / "CHANGELOG.md").read_text()
    found = re.search(r"^## " + re.escape(version) + r" [^\n]*\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    if version == "v0.9.0" and not found:
        found = re.search(r"^### 0\.9\.0 candidate\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    need(found, "Missing release notes")
    url = "https://github.com/" + REPO
    body = found[1].strip().replace("](website/", "](" + url + "/blob/" + version + "/website/")
    if version == "v0.9.0":
        body = body.replace("](docs/", "](" + url + "/blob/" + version + "/docs/")
    body += "\n\n## Verified delivery\n\n"
    body += "Source revision `" + data["candidateSHA"] + "`. "
    body += "[Publication run](" + url + "/actions/runs/" + os.environ["GITHUB_RUN_ID"] + ").\n\n"
    body += "[G2 packet](" + url + "/blob/" + os.environ["GITHUB_SHA"] + "/licensing/artifact-reviews/"
    body += version + "-" + packet + ".json) SHA-256 `" + packet + "`.\n\n"
    for target, value in sorted(data["digests"].items()):
        name = ("oci://ghcr.io/iacstack/charts/iacstack-controller --version " + version[1:] if target == "chart"
                else "ghcr.io/iacstack/iacstack-" + target + ":" + version)
        body += "- `" + name + "` — `" + value + "`\n"
    if "cliAssets" in data:
        body += "\n## kubectl plugin\n\n"
        body += "Verify the platform archive and `iacstack.yaml` against `kubectl-iacstack-SHA256SUMS`. "
        body += "Install the executable on PATH or use the local Krew manifest. Run `kubectl iacstack version`.\n\n"
        for name, checksum in sorted(data["cliAssets"].items()):
            body += "- `" + name + "` — `" + checksum + "`\n"
    body += "\n## Corresponding source\n\n`oras pull ghcr.io/iacstack/iacstack-controller@"
    body += data["sourceOCIDigest"] + "`\n\nArchive SHA-256 `" + data["sourceArchiveSHA256"] + "`.\n"
    return body


def anonymous_assets(version, assets, fetch=urllib.request.urlopen):
    for name, expected in sorted(assets.items()):
        url = "https://github.com/" + REPO + "/releases/download/" + version + "/" + name
        with fetch(url, timeout=120) as stream:
            need(stream.geturl().startswith("https://") and
                 hashlib.file_digest(stream, "sha256").hexdigest() == expected,
                 "Anonymous download differs: " + name)


def publish(record, packet, head, assets=None):
    version = record["version"]
    ticket = dict(version=version, candidateSHA=record["candidateSHA"], packet=packet,
                  draftID=int(os.environ["DRAFT_ID"]))
    assets = assets or {}
    verify_assets(draft(ticket)["assets"], assets)
    need(not gate["git"](CONTROL, "ls-remote", "--tags", "https://github.com/" + REPO,
                         "refs/tags/" + version), "Tag appeared during publication")
    previous = api("releases/latest")
    scope = read(CONTROL / "licensing/release-scopes" / (version + ".json"))
    need(previous["tag_name"] == scope["previousVersion"], "Unexpected Latest baseline")
    need(api("git/ref/heads/main")["object"]["sha"] == head, "Trusted control changed")
    result = api("releases/" + gate["run_id"](ticket["draftID"]), "PATCH",
                 dict(tag_name=version, target_commitish=record["candidateSHA"], draft=False,
                      name=version, prerelease=False, make_latest="true", body=notes(record, packet)))
    verify_assets(result["assets"], assets)
    need(not result["draft"] and not result["prerelease"] and
         result["tag_name"] == version and result["id"] == ticket["draftID"], "Unexpected public release")
    need(api("git/ref/tags/" + version)["object"]["sha"] == record["candidateSHA"]
         and api("releases/latest")["id"] == result["id"], "Verify public tag and Latest")
    if version == "v0.9.0":
        anonymous_assets(version, assets)
    print(result["html_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pack", "send", "open", "receive", "cleanup", "latest"))
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    work = gate["private_dir"](args.work)
    if args.phase == "pack":
        print(pack(gate["private_dir"](work / "private"), work / "handoff.tar"))
        return
    if args.phase == "cleanup":
        cleanup(work)
        return
    version, packet = os.environ["VERSION"], os.environ["PACKET"]
    need(version != "v0.9.0", "Use only the private release workflow for 0.9.0")
    record, head = review(version, packet)
    if args.phase == "open":
        open_draft(work, version, packet, record, head)
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("draft=" + gate["run_id"](read(work / "ticket.json")["draftID"]), file=out)
            print("candidate=" + record["candidateSHA"], file=out)
    elif args.phase == "send":
        send(work / "handoff.tar", read(work / "ticket.json"), record, head)
    elif args.phase == "receive":
        receive(work, read(work / "ticket.json"), record)
    else:
        publish(record, packet, head)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit("Delivery blocked: " + (str(exc) if isinstance(exc, ValueError)
                                                 else type(exc).__name__)) from None
