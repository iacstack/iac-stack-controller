# SPDX-License-Identifier: Apache-2.0
"""Prepare a pinned, per-attempt tool directory. Use only trusted workflow pins."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ARCH = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
DEFAULTS = {"terraform": ("TERRAFORM_VERSION", "1.17.3"), "tofu": ("OPENTOFU_VERSION", "1.13.13")}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            if not p.resolve().is_relative_to(root):
                raise ValueError("external link in prepared toolchain")
        if p.is_file():
            result[str(p.relative_to(root))] = sha(p)
    return result


def selection(tool):
    if not ARCH or platform.system() != "Linux":
        raise ValueError("unsupported runtime platform")
    if tool == "ansible":
        core = os.environ.get("ANSIBLE_CORE_VERSION", "2.21.7")
        runner = os.environ.get("ANSIBLE_RUNNER_VERSION", "2.4.3")
        lock = {("2.21.7", "2.4.3"): "ansible.lock",
                ("2.21.6", "2.4.2"): "ansible-alt.lock"}[core, runner]
        return dict(tool=tool, arch=ARCH, core=core, runner=runner, lock=lock,
                    digest=sha(HERE / lock))
    variable, default = DEFAULTS[tool]
    version = os.environ.get(variable, default)
    digest = json.loads((HERE / "archives.json").read_text())[tool][version][ARCH]
    return dict(tool=tool, arch=ARCH, version=version, digest=digest)


def install_archive(root, item):
    tool, v = item["tool"], item["version"]
    filename = f"{tool}_{v}_linux_{ARCH}.zip"
    base = (f"https://releases.hashicorp.com/terraform/{v}/" if tool == "terraform"
            else f"https://github.com/opentofu/opentofu/releases/download/v{v}/")
    cache = os.environ.get("IACSTACK_OFFLINE_MIRROR")
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp) / filename
        if cache:
            shutil.copyfile(Path(cache) / filename, archive)
        else:
            with urlopen(base + filename, timeout=90) as src, archive.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        if sha(archive) != item["digest"]:
            raise ValueError("archive digest mismatch")
        with ZipFile(archive) as z:
            binary = root / "bin" / tool
            binary.parent.mkdir()
            with z.open(tool) as src, binary.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            binary.chmod(0o555)
            for info in z.infolist():
                if not info.is_dir() and info.filename != tool:
                    dest = root / "notices" / info.filename
                    if not dest.resolve().is_relative_to(root / "notices"):
                        raise ValueError("invalid archive member")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, dest.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
    observed = subprocess.check_output([binary, "version", "-json"], env={
        "HOME": "/tmp", "CHECKPOINT_DISABLE": "1", "PATH": "/usr/bin:/bin"
    }, cwd="/tmp")
    if json.loads(observed)["terraform_version"] != v:
        raise ValueError("unexpected CLI version")


def install_ansible(root, item):
    import venv
    venv.EnvBuilder(with_pip=True, symlinks=False).create(root)
    python = root / "bin/python"
    pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    cache = os.environ.get("IACSTACK_OFFLINE_MIRROR")
    source = ["--no-index", "--find-links", cache] if cache else ["--index-url", "https://pypi.org/simple"]
    subprocess.run(pip + ["install", "--no-cache-dir", "--only-binary=:all:", "--require-hashes",
                          *source, "-r", HERE / item["lock"]], check=True, stdout=sys.stderr)
    subprocess.run(pip + ["check"], check=True, stdout=sys.stderr)
    installed = json.loads(subprocess.check_output(pip + ["inspect"]))
    versions = {p["metadata"]["name"].lower(): p["metadata"]["version"] for p in installed["installed"]}
    if (versions["ansible-core"], versions["ansible-runner"]) != (item["core"], item["runner"]):
        raise ValueError("unexpected Ansible versions")
    (root / "packages.json").write_text(json.dumps(versions, sort_keys=True))


def main(action, tool, directory):
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("run under the unprivileged workflow account")
    item = selection(tool)
    folder = Path(directory).resolve()
    root, receipt = folder / "payload", folder / "toolchain.json"
    if action == "prepare":
        folder.mkdir(exist_ok=False)
        root.mkdir()
        if tool == "ansible":
            install_ansible(root, item)
        else:
            install_archive(root, item)
        item["files"] = inventory(root)
        receipt.write_text(json.dumps(item, sort_keys=True, separators=(",", ":")))
    elif action == "verify":
        item["files"] = inventory(root)
        if not item["files"] or item != json.loads(receipt.read_text()):
            raise ValueError("toolchain changed")
    else:
        raise ValueError("invalid preparation mode")
    print(sha(receipt))


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, TypeError) as failure:
        sys.exit("Reference tool preparation failed: " + type(failure).__name__)
