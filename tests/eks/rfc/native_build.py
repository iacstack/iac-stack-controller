"""Build-time test adapter for reference execute.py. No AWS or cluster calls."""

from pathlib import Path
from policy_gate import add_plan_export


def replace(text, key, new):
    if text.count(key) != 1:
        raise ValueError("review frozen candidate hook " + key)
    return text.replace(key, new)


def adapt(source):
    source = replace(
        source,
        'binding = "kind:iacstack-quickstart/" + intent["stack"]',
        """
    key = os.environ["IACSTACK_S3_PREFIX"] + "/" + intent["stack"] + "/terraform.tfstate"
    binding = "s3:" + os.environ["AWS_REGION"] + ":" + os.environ["IACSTACK_S3_BUCKET"] + ":" + sha(key.encode())
    require(source["version"] == os.environ["SOURCE_SHA"])
    require(os.environ["IACSTACK_BACKEND"] == "s3")
    require(os.environ["IACSTACK_S3_PREFIX"].endswith("/state/" + os.environ["TF_VAR_test_run"]))
    require(len(uid) == 36 and set(uid) <= set("0123456789abcdef-"))
    bundle = os.environ["SESSION_PREFIX"] + "/workspace/" + uid + "/planned.tgz"
    # Store just the private plan, never credentials, provider binaries or scripts.
    def transport(operation):
        args = ["aws","s3api",operation,"--bucket",os.environ["IACSTACK_S3_BUCKET"],
                "--expected-bucket-owner",os.environ["EXPECTED_ACCOUNT"],"--key",bundle]
        if operation == "put-object":
            args += ["--body",str(plan),"--if-none-match","*","--server-side-encryption","AES256"]
        else:
            args.append(str(plan))
        call(*args)
""",
    )
    source = replace(source, 'cwd=work / "source" / source["path"]', 'cwd=work / "s3-module"')
    source = replace(
        source,
        '    if decision == "Deny":',
        """
    if not day2:
        recipe = os.environ["RECIPE"]
        if recipe in ("opa","combined"):
            decision = call("bash","/runner/scripts/opa.sh","-d","/runner/policy/profiles.json",
                            "-d","/runner/policy/kind.rego","-d","/runner/policy/engine.rego").decode().strip()
        if recipe.startswith("pg-"):
            decision = call("bash","/lab/policy-gate/evaluate.sh").decode().strip()
        if recipe in ("checkov","combined","pg-combined"):
            scan = call("python3","/runner/scripts/checkov.py").decode().strip()
            require(scan in ("Block","Pass"))
            if scan == "Block":
                decision = "Deny"
        if decision == "AutoApply":
            decision = "Allow"
        if decision in ("Allow","RequireApproval"):
            transport("put-object")
    if decision == "Deny":""",
    )
    source = replace(
        source,
        '    if decision == "RequireApproval":',
        """    if not day2:
        signal["drift"] = bool(document.get("resource_drift"))
    if decision == "RequireApproval":""",
    )
    source = replace(
        source,
        "    require(plan_id() == token)",
        """    else:
        # Restore the pinned source in a fresh TaskRun. Do not run a second plan for Apply.
        subprocess.run(["bash", scripts/"validate.sh"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["bash","-euc","source /runner/scripts/helpers/execution-context.sh; cd \\"$work_module_dir\\"; init_backend"],
                       check=True, stdout=subprocess.DEVNULL)
        transport("get-object")
    require(plan_id() == token)""",
    )
    source = replace(
        source,
        '             "--ttl", "1h", "--review-file", str(preview))',
        '             "--ttl", "1h", "--review-file", str(preview), *(["--require","chg"] if os.environ.get("RECIPE")=="guards" else []))',
    )
    source = replace(
        source,
        '        subprocess.run(["bash", scripts / "apply.sh"], check=True, stdout=subprocess.DEVNULL)',
        """
        # Tekton v1.18 forwards TERM to the entire step process group. Only
        # the interruption fixture installs forward.sh. Give that shell its
        # own group so the engine gets exactly one graceful interrupt, and
        # wait for the provider to persist state and release its own lock.
        if source["path"] == "tests/eks/suite/interruption":
            import signal as posix
            child = subprocess.Popen(["bash", scripts / "apply.sh"], stdout=subprocess.DEVNULL,
                                     start_new_session=True)
            def stop_once(*_):
                posix.signal(posix.SIGTERM, posix.SIG_IGN)
                child.terminate()
            posix.signal(posix.SIGTERM, stop_once)
            require(child.wait() == 0)
        else:
            subprocess.run(["bash", scripts / "apply.sh"], check=True, stdout=subprocess.DEVNULL)""",
    )
    return source


def build():
    def edit(file, marker, replacement):
        path = Path(file)
        path.write_text(replace(path.read_text(), marker, replacement))

    p = Path("execute.py")
    text = adapt(p.read_text())
    compile(text, "execute.py", "exec")
    p.write_text(text)
    edit(
        "scripts/helpers/execution-context.sh",
        '[[ "$module" == website/static/examples/quickstart/module ]]',
        '[[ "$module" == website/static/examples/quickstart/module || "$module" == tests/eks/suite/aws || "$module" == tests/eks/suite/interruption ]]',
    )
    edit(
        "scripts/helpers/backend.sh",
        '"-backend-config=key=$state_key"',
        '"-backend-config=key=$state_key" "-backend-config=workspace_key_prefix=$IACSTACK_S3_PREFIX/workspaces"',
    )
    edit(
        "scripts/validate.sh",
        "prepare_module\n",
        """prepare_module
if [[ "$module" == website/static/examples/quickstart/module ]]; then
  sed -i "s/iacstack-quickstart/$IACSTACK_E2E_NAMESPACE/g" "$work_module_dir/main.tf"
fi
""",
    )
    p = Path("scripts/plan.sh")
    p.write_text(add_plan_export(p.read_text()))
    edit(
        "scripts/apply.sh",
        '"$IAC_ENGINE" apply -input=false "$plan"\n',
        Path("forward.sh").read_text() + "\n",
    )
    edit(
        "scripts/apply.sh",
        "iacstack result --outcome Verified",
        """if [[ "$stack" == compose-producer ]]; then
  live=$(kubectl -n "$IACSTACK_E2E_NAMESPACE" get configmap "$stack" -o jsonpath='{.data.message}')
  [[ "$live" == "$TF_VAR_message" ]]
  iacstack result --outcome Verified --outputs-sha256 "$(printf %s "$live" | sha256sum | cut -d' ' -f1)"
else
  iacstack result --outcome Verified
fi""",
    )


if __name__ == "__main__":
    build()
