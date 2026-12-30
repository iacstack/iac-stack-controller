# SPDX-License-Identifier: Apache-2.0
"""Build and accept one plugin on its own OS and CPU. No registry access."""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

import custody as k

cli = k.gate["plugin"]
need = k.need


def notices(candidate, target, env):
    """Portable counterpart to collect-licenses.sh on macOS and Windows."""
    def go(*args):
        return subprocess.check_output(["go", *args], cwd=candidate, env=env)

    target.mkdir()
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        shutil.copyfile(candidate / name, target / name)
    shutil.copytree(candidate / "LICENSES", target / "LICENSES")
    tool = target / "third-party/go"
    tool.mkdir(parents=True)
    goroot = Path(go("env", "GOROOT").decode().strip())
    for name in ("LICENSE", "PATENTS"):
        if name == "LICENSE" or (goroot / name).is_file():
            shutil.copyfile(goroot / name, tool / name)
    (target / "toolchain.txt").write_bytes(go("version"))
    fmt = '{{with .Module}}{{if not .Main}}{{.Path}}{{"\\t"}}{{.Version}}{{"\\t"}}{{.Dir}}{{end}}{{end}}'
    rows = go("list", "-buildvcs=false", "-mod=readonly", "-deps", "-f", fmt, "./cmd/iacstack")
    prefixes = ("license", "licence", "copying", "copyright", "notice", "patents", "authors")
    with (target / "go-modules.tsv").open("xb") as out:
        for line in sorted(set(rows.decode().splitlines()) - {""}):
            module, version, folder = line.split("\t")
            base = Path(folder)
            found = False
            for path in base.rglob("*"):
                if path.is_file() and not path.is_symlink() and path.name.lower().startswith(prefixes):
                    dest = target / "third-party" / module / path.relative_to(base)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, dest)
                    found = True
            need(found, "Missing legal files")
            out.write(f"{module}\t{version}\n".encode())


def host():
    system = platform.system().lower()
    arch = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}[
        platform.machine().lower()]
    if os.environ.get("RUNNER_ARCH"):
        need(os.environ["RUNNER_ARCH"] == {"amd64": "X64", "arm64": "ARM64"}[arch], "Wrong native CPU")
    return system + "/" + arch


def install(local, scope, target):
    need(target == host() and target in cli["SUPPORTED"], "Native platform required")
    name = cli["filename"](scope["version"], target)
    archive = local / "kubectl-plugin" / name
    cli["verify_archive"](archive, scope, target, os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"])
    exe = cli["executable"](target.split("/")[0])
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        binary = folder / exe
        with zipfile.ZipFile(archive) as z:
            need(z.testzip() is None, "Corrupt ZIP")
            binary.write_bytes(z.read(exe))
        binary.chmod(0o700)
        kubectl = shutil.which("kubectl")
        if not kubectl:
            tool = folder / ("kubectl.exe" if os.name == "nt" else "kubectl")
            url = f"https://dl.k8s.io/release/v1.35.0/bin/{target}/{tool.name}"
            with urllib.request.urlopen(url, timeout=90) as response:
                tool.write_bytes(response.read())
            with urllib.request.urlopen(url + ".sha256", timeout=30) as response:
                need(response.read().decode().strip() == k.gate["sha"](tool), "kubectl checksum differs")
            tool.chmod(0o700)
            kubectl = str(tool)
        env = {key: os.environ[key] for key in ("SystemRoot", "PATHEXT", "TEMP", "TMP") if key in os.environ}
        env.update(PATH=str(folder), HOME=str(folder), KUBECONFIG=str(folder / "unused"))

        def run(*args):
            return subprocess.check_output([kubectl, *args], env=env, cwd=folder, text=True).strip()

        need(binary in map(Path, run("plugin", "list").splitlines()), "Plugin discovery failed")
        need(run("iacstack", "--help") and run("iacstack", "version") ==
             "kubectl-iacstack " + scope["version"], "Wrong CLI")
    return dict(platform=target, version=scope["version"], candidateSHA=scope["candidateSHA"],
                assetSHA256=cli["checksum"](archive), status="PASS", cleanInstall=True,
                pluginDiscovered=True, helpVerified=True, versionVerified=True)


def build(local, identity, target):
    need(target == host(), "Native platform required")
    local.mkdir(mode=0o700)
    scope = dict(identity, cliPlatforms=[target])
    cli["package"](k.ROOT, local, scope, os.environ.copy(), collector=notices)
    cli["asset_hashes"](local, scope)
    report = install(local, scope, target)
    for item in (cli["CHECKSUMS"], cli["KREW"]):
        (local / "kubectl-plugin" / item).unlink()
    k.gate["write"](local / "cli.json", report)
    return report


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as root:
        print(json.dumps(build(Path(root).resolve(strict=True) / "stage", dict(k.gate["source_id"](k.ROOT),
                         version="v0.8.7"), os.environ["TARGET"]), sort_keys=True))
