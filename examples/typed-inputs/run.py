"""Plan a bundled, provider-free module. Keep variable files and plans inside this Pod."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


MODULE = Path(__file__).with_name("main.tf")
RESULTS = Path("/tekton/results")
BINARY = {"argo": "terraform", "tekton": "tofu"}


class InvalidInput(ValueError):
    """Do not include a raw input or tool diagnostic in a failure."""


def invoke(*args, stdout=subprocess.PIPE):
    return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, stdout=stdout,
                          stderr=subprocess.DEVNULL, timeout=60).stdout


def require(valid):
    if not valid:
        raise InvalidInput()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def validate(values):
    # Validate before HCL can implicitly convert types. Platform settings never
    # become variables, backend arguments, filenames or subprocess commands.
    require(type(values) is dict and values.keys() <= {"label", "replicas", "enabled", "tags", "settings"})
    require(type(values.get("label", "")) is str)
    require(type(values.get("replicas", 0)) is int and values.get("replicas", 0) >= 0)
    require(type(values.get("enabled", False)) is bool)
    tags = values.get("tags", {})
    require(type(tags) is dict and all(type(v) is str for v in tags.values()))
    require(type(values.get("settings", {})) is dict)


def plan(binary, expected, module):
    validate(expected)
    Path("main.tf").write_bytes(module)
    variables = Path("variables.tfvars.json")
    with variables.open("xb") as stream:
        invoke("iacstack", "intent", "get", "inputs", stdout=stream)
    require(variables.stat().st_mode & 0o777 == 0o600)
    require(canonical(json.loads(variables.read_bytes())) == canonical(expected))
    invoke(binary, "init", "-backend=false", "-input=false", "-no-color", stdout=subprocess.DEVNULL)
    # Exit 2 (changes) is also an error for a module with no resources.
    invoke(binary, "plan", "-input=false", "-refresh=false", "-no-color", "-detailed-exitcode",
           "-var-file=variables.tfvars.json", "-out=review.plan", stdout=subprocess.DEVNULL)
    document = json.loads(invoke(binary, "show", "-json", "review.plan"))
    checks = document["checks"]
    require(len(checks) == 1 and checks[0]["status"] == "pass")
    # A check block can emit warnings without failing plan. Also verify the
    # actual values the tool encoded, including false, zero and empty objects.
    parsed = {name: document["variables"][name]["value"] for name in expected}
    require(canonical(parsed) == canonical(expected))
    require(not document.get("resource_changes"))


def main(engine):
    os.umask(0o077)
    if engine == "argo":
        # Empty output values on a failed task never report success.
        for name in ("resolved-source", "execution-result"):
            Path("/tmp", name).touch(mode=0o600)
    request = json.loads(invoke("iacstack", "intent", "read"))
    intent = request["intent"]
    module = MODULE.read_bytes().replace(b"\r\n", b"\n")
    revision = hashlib.sha256(module).hexdigest()
    binding = "local:typed-inputs:" + intent["uid"]
    require(intent["sourceRef"] == {"repository": "local", "path": "typed-inputs", "version": revision})
    require(intent["operation"] == "apply" and request.get("binding", binding) == binding)
    require(request.get("pinnedReference", revision) == revision)
    # No implicit .auto.tfvars, inherited CLI args, plugin mirror or backend.
    for key in list(os.environ):
        if key.startswith(("TF_", "TOFU_")):
            del os.environ[key]
    os.environ.update(CHECKPOINT_DISABLE="1", TF_IN_AUTOMATION="true")
    current = Path.cwd()
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        try:
            os.chdir(work)
            os.environ["HOME"] = work
            plan(BINARY[engine], intent["inputs"], module)
        finally:
            os.chdir(current)
    if engine == "argo":
        invoke("iacstack", "resolve", "--reference", revision, "--binding", binding)
        invoke("iacstack", "result", "--outcome", "NoChanges")
    else:
        signal = dict(uid=os.environ["IACSTACK_WORKFLOW_UID"], workflow=request["workflow"],
                      intentHash=request["intentHash"], reference=revision, binding=binding, decision="NoChanges")
        (RESULTS / "signal").write_text(canonical(signal))
        (RESULTS / "decision").write_text("NoChanges")
        (RESULTS / "plan-id").write_text("none")
    print("typed-plan-check-passed")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except InvalidInput:
        print("typed-input-rejected", file=sys.stderr)
        sys.exit(23)
    except Exception:
        print("typed-plan-failed", file=sys.stderr)
        sys.exit(24)
