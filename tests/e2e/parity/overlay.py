"""Instrument a disposable runner. Never replace the controller's authorization."""

from pathlib import Path


def edit(file, marker, replacement):
    path = Path(file)
    text = path.read_text()
    if text.count(marker) != 1:
        raise RuntimeError("Candidate contract changed: " + marker)
    path.write_text(text.replace(marker, replacement))


edit("scripts/validate.sh", "git init -q", "repository=/runner/source\ngit init -q")
edit(
    "scripts/helpers/execution-context.sh",
    "source_dir=/workspace/source",
    """
source_dir=/workspace/source
control() {
  kubectl -n iacstack-quickstart get cm "test-$stack" --ignore-not-found -o jsonpath='{.data.mode}'
}
hold() {
  for i in {1..160}; do
    mode=$(control)
    if [[ "$mode" != "$1" ]]; then return; fi
    if [[ $i == 1 ]]; then echo "FIXTURE_$1" >&2; fi
    sleep 1
  done
  exit 9
}
""",
)
edit(
    "scripts/validate.sh",
    "prepare_module",
    """
[[ "$(control)" != fail ]]
prepare_module
""",
)
edit(
    "scripts/plan.sh",
    "init_backend",
    """
init_backend
kubectl -n iacstack-quickstart get cm "$stack" --ignore-not-found -o jsonpath='{.metadata.resourceVersion}' >/workspace/target.version
""",
)
edit(
    "scripts/apply.sh",
    "  iacstack authorization claim",
    """
  hold preclaim
  now=$(kubectl -n iacstack-quickstart get cm "$stack" --ignore-not-found -o jsonpath='{.metadata.resourceVersion}')
  if [[ "$now" != "$(cat /workspace/target.version)" ]]; then
    echo TARGET_CHANGED >&2
    exit 3
  fi
  iacstack authorization claim""",
)
edit("scripts/apply.sh", '"$IAC_ENGINE" apply', 'hold claimed\n"$IAC_ENGINE" apply')
edit(
    "scripts/apply.sh",
    "iacstack result --outcome Verified",
    """
if [[ "$operation" == apply ]]; then
  live=$(kubectl -n iacstack-quickstart get cm "$stack" -o jsonpath='{.data.message}')
  [[ "$live" == "$TF_VAR_message" ]]
  iacstack result --outcome Verified --outputs-sha256 "$(printf %s "$live" | sha256sum | cut -d' ' -f1)"
else
  iacstack result --outcome Verified
fi
""",
)
edit(
    "execute.py",
    '    binding = "kind:iacstack-quickstart/" + intent["stack"]',
    """
    if os.environ.get("IACSTACK_BACKEND") == "s3":
        key = "state/" + intent["stack"] + "/terraform.tfstate"
        binding = "s3:us-east-1:parity-state:" + sha(key.encode())
        os.environ["TF_CLI_ARGS_init"] = ("-backend-config=use_path_style=true "
            "-backend-config=skip_credentials_validation=true -backend-config=skip_requesting_account_id=true "
            "-backend-config=skip_metadata_api_check=true")
        module_dir = work / "s3-module"
    else:
        binding = "kind:iacstack-quickstart/" + intent["stack"]
        module_dir = work / "source" / source["path"]
""",
)
edit("execute.py", 'cwd=work / "source" / source["path"]', "cwd=module_dir")
edit(
    "execute.py",
    """        for script in ("validate.sh", "plan.sh"):
            subprocess.run(["bash", scripts / script], check=True, stdout=subprocess.DEVNULL)""",
    """
        if os.environ["POLICY"] == "OPA":
            os.environ.update(POLICY_ENABLED="true", POLICY_PROFILES='["kind"]')
        stage = os.environ.get("PARITY_STAGE")
        if stage == "publish":
            # The two independent auxiliary results bind the saved plan and
            # the scan input on the attempt's private workspace before OPA.
            policy = (work / "policy-input.json").read_bytes()
            require(os.environ["PARITY_SCAN"] == sha(plan.read_bytes() + policy))
            require(os.environ["PARITY_COUNT"] == str(len(json.loads(policy)["changes"])))
            for key in ("plan-token", "plan-exit"):
                (Path("/tmp") / key).write_bytes((work / key).read_bytes())
            require(plan_id() == Path("/tmp/plan-token").read_text().strip())
        else:
            for script in ("validate.sh", "plan.sh"):
                subprocess.run(["bash", scripts / script], check=True, stdout=subprocess.DEVNULL)
            if stage == "save":
                for key in ("plan-token", "plan-exit"):
                    (work / key).write_bytes((Path("/tmp") / key).read_bytes())
                raise SystemExit(0)""",
)
edit(
    "execute.py",
    '    if decision == "Deny":',
    """
    if decision == "OPA":
        decision = call("bash", "/runner/scripts/opa.sh", "-d", "/runner/policy/engine.rego",
                        "-d", "/runner/policy/profiles.json", "-d", "/runner/policy/kind.rego").decode().strip()
        if decision == "AutoApply":
            decision = "Allow"
    if decision == "Deny":""",
)
edit(
    "execute.py",
    '    if decision == "RequireApproval":',
    """
    if not day2:
        signal["drift"] = bool(document.get("resource_drift"))
    if decision == "RequireApproval":""",
)


# Only this pinned lab alias supplies its Pod namespace via the Downward API.
edit(
    "execute.py",
    'binding = "kind:iacstack-quickstart/" + intent["stack"]',
    'binding = "kind:" + os.environ.get("SITE", "iacstack-quickstart") + "/" + intent["stack"]',
)
for script in (
    "scripts/helpers/backend.sh",
    "scripts/helpers/execution-context.sh",
    "scripts/plan.sh",
    "scripts/apply.sh",
):
    path = Path(script)
    path.write_text(path.read_text().replace("iacstack-quickstart", "${SITE:-iacstack-quickstart}"))
edit(
    "scripts/validate.sh",
    "prepare_module",
    """
prepare_module
if [[ "${KIND_INTERRUPT:-}" == true ]]; then
  cp /runner/interrupt.tf "$work_module_dir/barrier.tf"
fi
if [[ -n "${SITE:-}" ]]; then
  [[ "$SITE" == parity-a || "$SITE" == parity-b ]]
  sed -i "s/iacstack-quickstart/$SITE/g" "$work_module_dir/main.tf"
fi
""",
)
