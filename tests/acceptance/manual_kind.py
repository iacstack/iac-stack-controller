"""Replay reviewed Kind commands on a disposable hosted runner after publication."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


REPO = "iacstack/iac-stack-controller"
GUIDE = "website/content/docs/getting-started"
PAGES = ("install-cli", "quickstart", "quickstart-review")
ROOT = Path(__file__).resolve().parents[2]
LAB = "website/static/examples/kind-lab"
MANIFESTS = ("quickstart-values.yaml", "quickstart-manual.yaml", "quickstart-stack.yaml")


def blocks(text):
    return re.findall(r"^```bash\n(.*?)^```$", text, re.M | re.S)


def linux_steps(pages, decision):
    """Only select the reviewed Linux installation and one Kind decision path."""
    if decision not in ("approve", "reject"):
        raise ValueError(decision)
    install, guide, review = (pages[name] for name in PAGES)
    if len(guide) != 13 or len(install) < 2 or len(review) < 2 or guide[1:3] != install[:2]:
        raise ValueError("Check preflight and inline CLI installation before replay")
    choice = guide[10:12] if decision == "approve" else review[:2]
    commands = guide[:10] + choice + guide[12:]
    if re.findall(r"kubectl iacstack (approve|reject) ", "".join(commands)) != [decision]:
        raise ValueError("Require exactly one decision per session")
    expected = ("kind get clusters", "linux-amd64.zip", "kubectl plugin list", "kind create cluster ",
                "helm install argo-workflows", "helm install iacstack-controller",
                "quickstart-manual.yaml", "quickstart-stack.yaml", "kubectl iacstack steps ",
                "kubectl iacstack plan ", f"kubectl iacstack {decision} ", "finishedAt", "kind delete cluster ")
    # Fail on edits outside the supported command families instead of treating
    # an arbitrary new shell example as part of the acceptance procedure.
    prefixes = (
        "set -e", "umask ", "VERSION=", "ASSET=", "BIN=", "REF=", "LAB=", "WORKFLOW_UID=", "PLAN_ID=",
        "sha256sum ", "grep ", "test ", "mkdir ", "unzip ", "chmod ", "export PATH=",
        "export KUBECONFIG=", "kind get clusters", "kind create cluster ", "kind delete cluster ",
        "helm install ", "kubectl plugin list", "kubectl config current-context", "kubectl apply -f ",
        "kubectl create -f ", "kubectl get storageclass", "kubectl -n ", "kubectl iacstack ",
    )
    for block, marker in zip(commands, expected, strict=True):
        if marker not in block or re.search(r"(?i)\b(aws|eks|darwin|windows)\b|[;&|`<>]|\$\((?!(kubectl|sha256sum) )", block):
            raise ValueError(f"Unexpected commands in the {marker} block")
        if not all(line.startswith(prefixes) for line in block.replace("\\\n", " ").splitlines() if line):
            raise ValueError(f"Unexpected commands in the {marker} block")
    return commands


def session(pages, decision):
    """Preserve one shell across sections, choosing just one branch per lab."""
    script = ["set -eo pipefail"]
    for block in linux_steps(pages, decision):
        if "kubectl iacstack plan " in block:
            script.extend(["{", block, "} > reviewed.txt", "cat reviewed.txt"])
            continue
        if f"kubectl iacstack {decision} " in block:
            script.append(r"""
grep -Fq '1 to add, 0 to change, 0 to destroy' reviewed.txt
grep -Fq 'kubernetes_service_account_v1.example' reviewed.txt
grep -Fq 'Hello from Kind' reviewed.txt
grep -Eq 'automount_service_account_token *= *false' reviewed.txt
grep -Eq 'name *= *"hello-stack"' reviewed.txt
grep -Eq 'namespace *= *"iacstack-quickstart"' reviewed.txt
test -n "$WORKFLOW_UID"
test -n "$PLAN_ID"
kubectl -n platform-system get iacstack hello-stack -o json |
  jq -e --arg uid "$WORKFLOW_UID" --arg plan "$PLAN_ID" '.status.execution |
    .approvalState == "Pending" and .workflowUID == $uid and .approval.workflowUID == $uid
    and .approval.planID == $plan and (.approval.preview.sha256 | length == 64)'
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found -o name > before.txt
test ! -s before.txt
""")
        if "kind delete cluster " in block:
            script.append(r"""
kubectl -n platform-system get iacstack hello-stack -o json > stack.json
jq -e --arg uid "$WORKFLOW_UID" '.status.execution | .workflowUID == $uid and .closure == "Confirmed"' stack.json
kubectl -n iacstack-quickstart get serviceaccount hello-stack --ignore-not-found -o json > target.json
""")
            if decision == "approve":
                script.append(r"""
jq -e '.status.execution.reason == "Verified"' stack.json
jq -e '.metadata.annotations.message == "Hello from Kind" and .automountServiceAccountToken == false' target.json
""")
            else:
                script.append(r"""
jq -e '.status.result.reason == "ApprovalRejected"' stack.json
test ! -s target.json
""")
        script.append(block)
    return "\n".join(script)


def require_release_guide(pages, version):
    """Never substitute a tag for a preview branch or alter a command at runtime."""
    lines = "".join(pages["quickstart"]).splitlines()
    for key, value in (("VERSION", version), ("REF", version),
                       ("LAB", f"https://raw.githubusercontent.com/{REPO}/$REF/{LAB}")):
        if [line for line in lines if line.startswith(key + "=")] != [f"{key}={value}"]:
            raise SystemExit("Require the literal published release tag and matching lab URL")
    for name in MANIFESTS:
        if not any(f'"$LAB/{name}"' in line for line in lines):
            raise SystemExit(f"Missing reviewed manifest reference: {name}")


def check_downloads(work, assets, release):
    """Verify the exact release bytes before starting the tutorial shell."""
    for name in assets:
        entries = [a for a in release["assets"] if a["name"] == name]
        if len(entries) != 1:
            raise SystemExit("Missing or ambiguous plugin asset")
        with (work / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if entries[0].get("digest") != f"sha256:{digest}":
            raise SystemExit(f"Release digest mismatch: {name}")
    archive, sums = assets
    matches = [line for line in (work / sums).read_text(encoding="utf-8").splitlines()
               if line.endswith("  " + archive)]
    with (work / archive).open("rb") as stream:
        expected = hashlib.file_digest(stream, "sha256").hexdigest()
    if matches != [f"{expected}  {archive}"]:
        raise SystemExit("Require one matching published plugin checksum")


def run(version):
    if not all(os.environ.get(k) == v for k, v in {
        "GITHUB_ACTIONS": "true", "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": REPO,
        "GITHUB_WORKFLOW_REF": f"{REPO}/.github/workflows/documentation-acceptance.yml@refs/heads/main",
        "RUNNER_OS": "Linux",
    }.items()):
        raise SystemExit("Use the official hosted documentation dispatch on main")
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-[a-z]+\.\d+)?", version):
        raise SystemExit("Invalid release tag")
    pages = {name: blocks((ROOT / GUIDE / f"{name}.md").read_text(encoding="utf-8")) for name in PAGES}
    get = ["curl", "-fsSL", "--retry", "2"]
    release = json.loads(subprocess.check_output(get + [
        f"https://api.github.com/repos/{REPO}/releases/tags/{version}"]))
    names = {a["name"] for a in release["assets"]}
    pinned = all(f"VERSION={version}" in "".join(pages[name]).splitlines() for name in PAGES[:2])
    # Older releases predate the plugin. Never turn a missing asset or a
    # stale guide for a plugin-capable release into a successful skip.
    release_number = tuple(map(int, version[1:].split("-")[0].split(".")))
    if release_number < (0, 7, 0) and not pinned and not any(n.startswith("kubectl-iacstack-") for n in names):
        print("N/A: historical release without the standalone plugin")
        return
    assets = [f"kubectl-iacstack-{version}-linux-amd64.zip", "kubectl-iacstack-SHA256SUMS"]
    if (not pinned or not set(assets) <= names or release["tag_name"] != version
            or release["draft"] or release["prerelease"]):
        raise SystemExit("Require the published plugin and matching guide revision")
    require_release_guide(pages, version)
    # Only compare with public source. Never execute downloaded documentation.
    tagged = {}
    for name in PAGES:
        source = subprocess.check_output(get + [
            f"https://raw.githubusercontent.com/{REPO}/{version}/{GUIDE}/{name}.md"], text=True)
        tagged[name] = blocks(source)
    require_release_guide(tagged, version)
    for name in MANIFESTS:
        published = subprocess.check_output(get + [
            f"https://raw.githubusercontent.com/{REPO}/{version}/{LAB}/{name}"])
        if published != (ROOT / LAB / name).read_bytes():
            raise SystemExit(f"Published manifest differs from the reviewed source: {name}")
    for decision in ("reject", "approve"):
        if linux_steps(tagged, decision) != linux_steps(pages, decision):
            raise SystemExit("Guide commands differ from the published release")
    for decision in ("reject", "approve"):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            for asset in assets:
                subprocess.run(get + [f"https://github.com/{REPO}/releases/download/{version}/{asset}",
                                      "-o", asset], cwd=work, check=True)
            check_downloads(work, assets, release)
            # No source checkout, Go, kubectl plugin, Argo token or host kubeconfig
            # in the tutorial environment. Kind uses the runner's Docker socket.
            tools = work / "bin"
            tools.mkdir()
            for tool in "bash cat chmod docker grep helm jq kind kubectl mkdir sha256sum unzip".split():
                (tools / tool).symlink_to(shutil.which(tool))
            env = {"PATH": str(tools), "HOME": directory, "KUBECONFIG": str(work / "empty")}

            def clusters():
                return subprocess.check_output(["kind", "get", "clusters"], env=env, cwd=work, text=True).split()

            if clusters():
                raise SystemExit("Expected a fresh runner with no Kind clusters")
            try:
                subprocess.run(["bash", "-c", session(pages, decision)], cwd=work,
                               check=True, env=env, stdin=subprocess.DEVNULL)
                if clusters():
                    raise SystemExit("Kind guide left a cluster")
            finally:
                if "iacstack-manual" in clusters():
                    subprocess.run(["kind", "delete", "cluster", "--name", "iacstack-manual"],
                                   cwd=work, check=True, env=env)
            print(f"PASS Kind manual {decision} {version}")


if __name__ == "__main__":
    run(sys.argv[1])
