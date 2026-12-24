"""Fail before AWS unless the frozen source contains the complete v0.5 profile."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

REPO = "iacstack/iac-stack-controller"
BRANCH = "refs/heads/test/alpha3-eks-homologation"
OLD_SOURCE = "d1f258b65b466e6f876840bc2a460edf85004a50"
ASSETS = (
    "config/crd/run-request.yaml", "charts/iacstack-controller/crds/run-request.yaml",
    "internal/controller/run_request.go", "internal/cli/run_request.go",
    "examples/day2-ondemand/workflow.yaml", "examples/day2-ondemand/setup.yaml",
    "examples/day2-ondemand/stack.yaml", "examples/day2-ondemand/controller-values.yaml",
    "config/crd/claim.yaml", "config/crd/retry-request.yaml", "config/crd/check-request.yaml",
    "examples/tekton/execute.py", "examples/dependency-impact/iacstack-check",
    "examples/observability/grafana-dashboard.json", "examples/observability/prometheus-rules.yaml",
)

def require(value, message):
    if not value:
        raise ValueError(message)

def source_preflight(candidate, sha, tree, profile):
    require(profile == "v050", "Unknown qualification profile")
    require(re.fullmatch(r"[0-9a-f]{40}", sha or "") and re.fullmatch(r"[0-9a-f]{40}", tree or ""), "Invalid frozen source identity")
    require(sha != OLD_SOURCE, "The historical candidate cannot run the v050 profile; freeze a reviewed source first")
    candidate = Path(candidate)
    require(candidate.is_dir() and not candidate.is_symlink(), "Missing dedicated candidate checkout")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(candidate), *args], text=True).strip()
    require(git("rev-parse", "HEAD") == sha and git("rev-parse", "HEAD^{tree}") == tree, "Candidate checkout differs from frozen commit/tree")
    require(not git("status", "--porcelain"), "Candidate checkout contains uncommitted inputs")
    # Docker COPY/Go may include ignored files absent from the frozen tree.
    roots = ["api", "cmd", "internal", "LICENSES", "scripts", "charts", "licensing/engines",
             "website/content", "website/layouts", "website/assets", "website/static"]
    require(not git("ls-files", "--others", "--exclude-standard", "-z") and
            not git("ls-files", "--others", "-z", "--", *roots),
            "Frozen candidate contains untracked or ignored source/build inputs")
    hashes = {}
    for name in ASSETS:
        file = candidate / name
        require(file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(candidate.resolve()), "Required candidate feature asset missing or unsafe: " + name)
        hashes[name] = hashlib.sha256(file.read_bytes()).hexdigest()
    require(hashes[ASSETS[0]] == hashes[ASSETS[1]], "Candidate canonical/chart RunRequest CRDs differ")
    return {"profile": profile, "candidateSHA": sha, "candidateTree": tree, "assetSHA256": hashes, "cloudExecuted": False}

def identity_preflight(caller, role, env):
    account, arn = env["AWS_ACCOUNT_ID"], env["AWS_ROLE_ARN"]
    run, actor = env["GITHUB_RUN_ID"], env["EKS_EXPECTED_ACTOR_ID"]
    require(re.fullmatch(r"[0-9]{12}", account) and re.fullmatch(r"[1-9][0-9]*", run), "Invalid protected identity inputs")
    require(arn == "arn:aws:iam::" + account + ":role/iacstack-e2e-github", "Unexpected lab role")
    require(caller.get("Account") == account and caller.get("Arn") == "arn:aws:sts::" + account + ":assumed-role/iacstack-e2e-github/eks-e2e-" + run, "Actual AWS account/role/session differs from approved job")
    if env.get("EKS_OPERATION") == "down":
        # The protected OIDC assumption and exact STS session are mandatory.
        # Additional IAM reads must not strand an already owned costly session.
        return {"accountRoleAndSession": "VERIFIED", "actualOIDCTrust": "NOT_RECHECKED_FOR_OWNED_TEARDOWN", "credentialsRecorded": False}
    current = role.get("Role", {})
    require(current.get("Arn") == arn and current.get("MaxSessionDuration", 0) >= 7200, "Actual IAM role differs from bounded session requirements")
    provider = "token.actions.githubusercontent.com"
    expected = {
        "aud": "sts.amazonaws.com", "repository_id": "1476867410",
        "repository_owner_id": "362765972", "actor_id": actor, "ref": BRANCH,
    }
    subjects = {"repo:" + REPO + ":environment:aws-e2e", "repo:iacstack@362765972/iac-stack-controller@1476867410:environment:aws-e2e"}
    statements = current.get("AssumeRolePolicyDocument", {}).get("Statement", [])
    require(len(statements) == 1, "Unexpected additional role trust statement")
    statement = statements[0]
    require(statement.get("Effect") == "Allow" and statement.get("Action") == "sts:AssumeRoleWithWebIdentity" and statement.get("Principal") == {"Federated": "arn:aws:iam::" + account + ":oidc-provider/" + provider}, "Unexpected OIDC trust principal/action")
    condition = statement.get("Condition", {})
    require(set(condition) == {"StringEquals"}, "Unexpected OIDC condition operators")
    actual = condition["StringEquals"]
    require(set(actual) == {provider + ":" + x for x in [*expected, "sub"]}, "Unexpected OIDC trust claim set")
    def values(value):
        return set(value if isinstance(value, list) else [value])
    for name, value in expected.items():
        require(values(actual.get(provider + ":" + name)) == {value}, "Actual OIDC trust differs for " + name)
    require(values(actual[provider + ":sub"]) and values(actual[provider + ":sub"]).issubset(subjects), "Actual OIDC subject is not the protected repository/environment")
    return {"accountRoleAndSession": "VERIFIED", "actualOIDCTrust": "VERIFIED", "credentialsRecorded": False}

def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["source", "identity"])
    args = parser.parse_args()
    out = Path(os.environ["EKS_TEST_OUTPUT_DIR"])
    if args.action == "source":
        result = source_preflight(os.environ["EKS_CANDIDATE_DIR"], os.environ["EKS_CANDIDATE_SHA"], os.environ["EKS_EXPECTED_CANDIDATE_TREE"], os.environ["EKS_QUALIFICATION_PROFILE"])
    else:
        result = identity_preflight(json.loads((out / "caller.json").read_text()), {} if os.environ.get("EKS_OPERATION") == "down" else json.loads((out / "actual-lab-role.json").read_text()), os.environ)
    (out / ("v050-" + args.action + "-preflight.json")).write_text(json.dumps(result, indent=2) + "\n")
    print("Protected v050 " + args.action + " preflight passed")

if __name__ == "__main__":
    main()
