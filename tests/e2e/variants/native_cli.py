"""Exercise the unversioned plugin on its own host. No distribution artifacts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import time
from tempfile import TemporaryDirectory


def run(*args, reject=False):
    result = subprocess.run(args, text=True, capture_output=True, timeout=1500)
    print("exit", Path(args[0]).name, args[1], result.returncode, "stderr bytes", len(result.stderr))
    if reject:
        assert result.returncode != 0 and result.stderr.strip()
    else:
        if result.returncode:
            print(result.stderr[-500:])
        assert result.returncode == 0
    return result


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


assert __debug__
host = os.environ["TARGET"]
revision = os.environ["GITHUB_SHA"]
machine = platform.machine().lower()
arch = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64"}[machine]
assert platform.system().lower() + "/" + arch == host
assert os.environ["RUNNER_ARCH"] == {"amd64": "X64", "arm64": "ARM64"}[arch]
assert run("go", "env", "GOHOSTOS", "GOHOSTARCH", "GOOS", "GOARCH").stdout.split() == host.split("/") * 2
print("native", host, machine, revision, run("go", "version").stdout.strip())
for document in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "go.mod", "go.sum"):
    print(document, digest(document))
with TemporaryDirectory() as directory:
    root = Path(directory)
    exe = root / ("kubectl-iacstack.exe" if os.name == "nt" else "kubectl-iacstack")
    run("go", "build", "-mod=readonly", "-buildvcs=true", "-o", exe, "./cmd/iacstack")
    meta = run("go", "version", "-m", exe).stdout
    assert "vcs.revision=" + revision in meta and "vcs.modified=false" in meta
    print("dev", digest(exe), "modules", meta.count("\tdep\t"), sha256(meta.encode()).hexdigest())
    version = run(exe, "version")
    assert version.stdout.strip() == "kubectl-iacstack dev" and not version.stderr
    run(exe, "--help")
    run(exe, "version", "--unknown-flag", reject=True)
    for command in (["history", "network", "--receipts"], ["composition", "history", "web"]):
        refused = run(exe, *command, "-n", "isolated", reject=True)
        assert refused.returncode == 2
    print("PASS retired commands rejected before API access")
    for engine in ("argo", "tekton"):
        for tool in ("terraform", "opentofu"):
            dest = root / (engine + "-" + tool)
            run(exe, "generate", "workflow", "--engine", engine, "--tool", tool, "--output", dest)
            path = dest / "workflow.yaml"
            receipt = run(exe, "contract", "validate", path, "--output", "json")
            obj = json.loads(receipt.stdout)
            assert obj["engine"] == engine and obj["code"] == 0 and obj["reason"] == "StaticProfileValid"
            assert not receipt.stderr
            print("PASS", engine, tool, digest(path), obj["reason"])
    # Windows may briefly hold the executable after the last process exits.
    # Retry only this generated file and only the sharing violation.
    deadline = time.monotonic() + 15
    while True:
        try:
            exe.unlink()
            break
        except PermissionError as exc:
            if getattr(exc, "winerror", None) != 32 or time.monotonic() >= deadline:
                raise
            time.sleep(0.25)
assert not exe.exists() and not root.exists()
print("PASS temporary binary and directory removed")
print("PASS native-dev", host, revision)
