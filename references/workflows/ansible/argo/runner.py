"""Generic Argo reference for trusted, reviewed Ansible projects."""
from hashlib import file_digest, sha256
import json
import yaml
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path("/work/attempt")
PROJECT = ROOT / "project"
DEPS = ROOT / "dependencies"
VARS = ROOT / "vars.json"
CONFIG = Path(__file__).with_name("platform.json")


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def write_json(path, value):
    path.write_bytes(canonical(value))


def read_json(path):
    return json.loads(path.read_bytes())


def command(*args, cwd=None, env=None, timeout=600):
    # Tool diagnostics may contain inventory values or credentials. Do not print them.
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=timeout)
    require(result.returncode == 0, "ToolFailed")
    return result.stdout


def cli(*args):
    return command("iacstack", *args)


def request():
    req = json.loads(cli("intent", "read"))
    intent = req["intent"]
    require(req["workflow"] == os.environ["WORKFLOW"] and
            bool(os.environ.get("IACSTACK_WORKFLOW_UID")), "WorkflowIdentity")
    require(intent["operation"] == "apply" and not intent["deleting"], "ApplyOnly")
    return req


def resolve(req):
    source = req["intent"]["sourceRef"]
    # The platform enrolls exact sources; the stack chooses one in its intent.
    entries = read_json(CONFIG)["approvedSources"]
    matching = [entry for entry in entries if entry["sourceRef"] == source]
    require(len(matching) == 1, "SourceNotApproved")
    entry = matching[0]
    url, revision = source["repository"], source["version"]
    folder = Path(source["path"])
    require(re.fullmatch(r"https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+", url)
            and re.fullmatch(r"[0-9a-f]{40}", revision)
            and not folder.is_absolute() and ".." not in folder.parts, "SourceFormat")
    require(req.get("pinnedReference", revision) == revision, "ReferenceChanged")
    inputs = req["intent"]["inputs"]
    required, optional = set(entry["requiredInputs"]), set(entry["optionalInputs"])
    binding = entry["bindingInputs"]
    require(isinstance(inputs, dict) and required <= inputs.keys() <= required | optional
            and isinstance(binding, list) and set(binding) <= required
            and type(entry["checkMode"]) is bool, "InputOrCheckProfile")
    return entry, source, inputs


def file_hash(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def bundle_digest():
    # Bind the prepared project, installed dependencies and frozen typed values.
    # Artifacts and temporary Ansible caches are deliberately outside this bundle.
    manifest = []
    for base in (PROJECT, DEPS):
        for path in sorted(base.rglob("*")):
            if path.is_symlink():
                manifest.append((str(path.relative_to(ROOT)), "link", os.readlink(path)))
            elif path.is_file():
                manifest.append((str(path.relative_to(ROOT)), path.stat().st_mode,
                                 file_hash(path)))
    return digest([manifest, sha256(VARS.read_bytes()).hexdigest()])


def git_checkout(source):
    checkout = ROOT / "checkout"
    checkout.mkdir(mode=0o700)
    # No mutable branch/tag or implicit credentials. Private Git is a platform extension.
    env = dict(PATH=os.environ["PATH"], HOME="/tmp", GIT_TERMINAL_PROMPT="0",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null", GIT_ALLOW_PROTOCOL="https")
    def git(*args):
        return command("git", "-c", "http.followRedirects=false", *args,
                       cwd=checkout, env=env)
    git("init", "-q")
    git("fetch", "--depth=1", "--no-tags", source["repository"], source["version"])
    git("checkout", "--detach", "--quiet", source["version"])
    require(git("rev-parse", "HEAD").decode().strip() == source["version"], "CheckoutChanged")
    module = (checkout / source["path"]).resolve(strict=True)
    require(module.is_relative_to(checkout) and module.is_dir(), "ProjectPath")
    require(not any(p.is_symlink() for p in module.rglob("*")), "ProjectSymlink")
    shutil.copytree(module, PROJECT, ignore=shutil.ignore_patterns(".git"))
    shutil.rmtree(checkout)
    require((PROJECT / "playbook.yml").is_file() and
            (PROJECT / "inventory.yml").is_file(), "ProjectFiles")


def ansible_env():
    env = dict(os.environ)
    for name in ("INTENT", "WORKFLOW", "IACSTACK_WORKFLOW_UID"):
        env.pop(name, None)
    env.update(PYTHONPATH=str(DEPS / "python"), PYTHONDONTWRITEBYTECODE="1",
               ANSIBLE_COLLECTIONS_PATH=str(DEPS / "collections"),
               ANSIBLE_ROLES_PATH=str(DEPS / "roles"), ANSIBLE_RETRY_FILES_ENABLED="false",
               ANSIBLE_HOME=str(ROOT / "runtime" / "ansible-home"),
               ANSIBLE_LOCAL_TEMP=str(ROOT / "runtime" / "ansible-local"))
    return env


def prepare(req):
    entry, source, inputs = resolve(req)
    ROOT.mkdir(mode=0o700)
    DEPS.mkdir()
    (ROOT / "runtime").mkdir()
    git_checkout(source)
    # A module reads deployment.*, never unrestricted top-level extra vars.
    write_json(VARS, {"deployment": inputs})
    for folder in ("python", "collections", "roles"):
        (DEPS / folder).mkdir()
    env = ansible_env()
    if (PROJECT / "requirements.txt").is_file():
        command(sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                "--target", str(DEPS / "python"), "-r", "requirements.txt",
                cwd=PROJECT, env=env)
    if (PROJECT / "requirements.yml").is_file():
        # A combined Galaxy file may declare roles, collections, or both.
        requirements = yaml.safe_load((PROJECT / "requirements.yml").read_text())
        require(isinstance(requirements, dict)
                and requirements.keys() <= {"roles", "collections"}, "GalaxyRequirements")
        for kind, key in (("collection", "collections"), ("role", "roles")):
            if requirements.get(key):
                command("ansible-galaxy", kind, "install", "-r", "requirements.yml",
                        "-p", str(DEPS / key), cwd=PROJECT, env=env)

    # A platform-reviewed inventory and explicit immutable target keys form the binding.
    binding = digest([source["repository"], source["path"],
                      sha256((PROJECT / "inventory.yml").read_bytes()).hexdigest(),
                      {key: inputs[key] for key in entry["bindingInputs"]}])
    require(req.get("binding", binding) == binding, "TargetBindingChanged")
    write_json(ROOT / "context.json", {
        "intentHash": req["intentHash"], "workflow": req["workflow"],
        "workflowUID": os.environ["IACSTACK_WORKFLOW_UID"], "reference": source["version"],
        "binding": binding, "bundle": bundle_digest(), "checkMode": entry["checkMode"],
        "platform": sha256(CONFIG.read_bytes()).hexdigest()
    })
    cli("execution", "binding", "--reference", source["version"], "--binding", binding)


def context(req):
    saved = read_json(ROOT / "context.json")
    resolve(req)
    require(saved["intentHash"] == req["intentHash"] and saved["workflow"] == req["workflow"]
            and saved["workflowUID"] == os.environ["IACSTACK_WORKFLOW_UID"]
            and saved["platform"] == sha256(CONFIG.read_bytes()).hexdigest()
            and saved["bundle"] == bundle_digest(), "PreparedBundleChanged")
    return saved


def run_playbook(phase):
    # Runner API keeps all raw output/artifacts on the private per-attempt PVC.
    import ansible_runner
    identity = {key: os.environ.pop(key) for key in
                ("INTENT", "WORKFLOW", "IACSTACK_WORKFLOW_UID") if key in os.environ}
    try:
        runner = ansible_runner.run(
            private_data_dir=str(ROOT), project_dir=str(PROJECT),
            inventory=str(PROJECT / "inventory.yml"), playbook="playbook.yml",
            extravars=read_json(VARS), envvars=ansible_env(),
            cmdline="--check" if phase == "check" else "",
            quiet=True, suppress_env_files=True, ident=phase, timeout=900
        )
    finally:
        os.environ.update(identity)
    require(runner.rc == 0 and runner.status == "successful", "PlaybookFailed")
    stats = runner.stats or {}
    require(stats.get("ok"), "NoSuccessfulHosts")
    require(not any(stats.get("failures", {}).values())
            and not any(stats.get("dark", {}).values()), "HostFailed")
    return sum(stats.get("changed", {}).values())


def check(req):
    saved = context(req)
    if saved["checkMode"]:
        # Only enroll playbooks whose read-only behavior the platform has qualified.
        changed = run_playbook("check")
        evidence = {"kind": "CheckMode", "predictedChangedTasks": changed}
    else:
        # Syntax validation is not drift detection or evidence of NoChanges.
        command("ansible-playbook", "--syntax-check", "-i", "inventory.yml", "playbook.yml",
                "-e", "@" + str(VARS), cwd=PROJECT, env=ansible_env())
        evidence = {"kind": "SyntaxOnly"}
    context(req)
    write_json(ROOT / "check.json", evidence)
    print("Check evidence:", evidence)


def proposal(req):
    saved = context(req)
    evidence = read_json(ROOT / "check.json")
    require(evidence.get("kind") == ("CheckMode" if saved["checkMode"] else "SyntaxOnly"),
            "MissingCheckEvidence")
    return "ansible-" + digest([saved, evidence])


def authorization(req):
    token = proposal(req)
    (ROOT / "token").write_text(token)
    cli("authorization", "request", "--token", token)


def apply(req):
    token = proposal(req)
    require((ROOT / "token").read_text() == token, "ProposalChanged")
    # Once this step is entered, never replay it after an ambiguous response.
    with (ROOT / "claim-attempted").open("x") as marker:
        marker.write(token)
        marker.flush()
        os.fsync(marker.fileno())
    cli("authorization", "claim", "--token", token, "--timeout", "2m")
    changed = run_playbook("apply")
    # Module-owned verification/health tasks must fail the playbook on failure.
    # Even an idempotent Apply was executed under a claim: don't report NoChanges.
    cli("execution", "result", "--outcome", "Verified",
        "--reason", "PlaybookVerified", "--detail", "changedTasks=" + str(changed))
    print("Apply completed; module verification passed")


if __name__ == "__main__":
    os.umask(0o077)
    phase = sys.argv[1]
    try:
        {"prepare": prepare, "check": check, "authorization": authorization,
         "apply": apply}[phase](request())
    except Exception as error:
        # No raw exception, inventory, subprocess output or secrets in Pod logs.
        sys.exit("Ansible reference stopped at " + phase + " (" + type(error).__name__ + ")")
