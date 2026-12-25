"""Policy Gate v1.2.1 is the decision maker. Keep its full report private."""
from hashlib import sha256
import json
import re
import subprocess


class EvaluationError(RuntimeError):
    pass


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise EvaluationError("Duplicate field")
    return obj


def digest(path):
    return "sha256:" + sha256(path.read_bytes()).hexdigest()


def decision(raw, plan, deploy, context, profile, revision):
    try:
        report = json.loads(raw, object_pairs_hook=unique)
        d = report["deployment_decision"]
        if not (report["schema_version"] == "1" and report["evaluation_status"] == "completed"
                and report["profile"] == profile and report["plan_digest"] == digest(plan)
                and report["policy_source"]["git_revision"] == revision
                and report["summary"]["rules_evaluated"] > 0
                and d["action"] in ("Allow", "RequireApproval", "Deny")
                and (report["summary"]["rules_indeterminate"] == 0 or d["action"] == "Deny")
                and isinstance(d["reason"], str) and d["reason"].strip()
                and len(d["reason"].splitlines()) == 1
                and d["context_digest"] == digest(context) and d["policy_digest"] == digest(deploy)):
            raise EvaluationError("Invalid decision or binding")
        return d["action"]
    except (TypeError, KeyError, ValueError, OSError) as exc:
        raise EvaluationError("Incomplete evaluation") from exc


def evaluate(root, policy, plan, environment, operation, binary="iac-policy-gate"):
    if operation not in ("apply","destroy") or not re.fullmatch("[A-Za-z0-9._-]{1,64}", environment):
        raise EvaluationError("Invalid deployment context")
    context = plan.with_name("context.json")
    context.write_text(json.dumps(dict(environment=environment, operation=operation),
                                  separators=(",",":")), encoding="utf8")
    config, deploy = [(root / policy[k]).resolve(strict=True) for k in ("config","deploy")]
    if any(not path.is_relative_to(root) or not path.is_file() for path in (config,deploy)):
        raise EvaluationError("Policy file outside checkout")
    def gate(*args):
        try:
            return subprocess.run([binary,*args],check=True,cwd=root,capture_output=True,
                                  stdin=subprocess.DEVNULL,timeout=180).stdout
        except (OSError,subprocess.SubprocessError) as exc:
            raise EvaluationError("Gate unavailable or evaluation failed") from exc
    if gate("version").strip() != b"v1.2.1":
        raise EvaluationError("Gate version mismatch")
    raw = gate("evaluate","--plan",str(plan),"--config",str(config),"--profile",policy["profile"],
               "--deploy-policy",str(deploy),"--deploy-context",str(context),"--format","json")
    return decision(raw,plan,deploy,context,policy["profile"],policy["revision"])
