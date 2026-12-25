"""Bounded, inspection-only reference. ASCII fixture domain, no external I/O."""
from hashlib import sha256
import json
from pathlib import Path

RECIPES = json.loads(Path(__file__).with_name("recipes.json").read_bytes())


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def request(recipe):
    action, target, _, scope = RECIPES[recipe]
    revision = digest(RECIPES[recipe])
    intent = dict(stack=recipe, namespace="lab", uid="fixture-" + recipe, generation=1,
                  revisionAnnotation="", deleting=False, operation="apply",
                  sourceRef=dict(repository="local", path=recipe, version=revision),
                  inputs=dict(action=action, target=target, inspect=True))
    key = digest(intent)
    return dict(intent=intent, workflow=recipe + "-" + key[:16] + "-1",
                intentHash=key, pinnedReference=revision, binding=scope + ":" + target)


def inspect(recipe, engine, message, uid, read_back):
    # Only the seven fixed local examples are supported. Compare all fields,
    # including omitted vs empty, before handing off to an independent reader.
    expected = request(recipe)
    if (engine not in ("argo", "tekton") or uid != "lab-" + engine
            or digest(message) != digest(expected)):
        raise ValueError("RequestMismatch")
    _, target, desired, scope = RECIPES[recipe]
    actual = read_back(scope, target)
    if actual != desired:
        raise ValueError("PostconditionMissing")
    identity = {k: expected[k] for k in ("workflow", "intentHash")}
    resolved = dict(identity, reference=expected["pinnedReference"], binding=expected["binding"])
    if engine == "tekton":
        return {"signal": dict(resolved, uid=uid, decision="NoChanges"),
                "decision": "NoChanges", "plan-id": "none"}
    return {"execution-binding": resolved, "execution-result": dict(identity, outcome="NoChanges")}
