#!/usr/bin/env python3
"""Read a complete kubectl v1/List from stdin before a string-only rollback.

Freeze writers first, use an all-namespace reader and enable pipefail. A valid
list cannot prove kubectl succeeded or that the caller saw every resource.
"""

import json
import math
import re
import sys


KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


class Blocked(Exception):
    """Only constant field categories may reach the console."""


def require(ok, field="structure"):
    if not ok:
        raise Blocked(field)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate-key")
        key.encode("utf-8")
        result[key] = value
    return result


def finite(token):
    value = float(token)
    require(math.isfinite(value), "invalid-json")
    return value


def obj(value, field="structure"):
    require(isinstance(value, dict), field)
    return value


def text(value, limit, *, required=False, override=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value):
        return False
    value.encode("utf-8")  # Reject escaped, unpaired surrogates.
    return not (override and CONTROL.search(value))


def inputs(values, field, *, override=False):
    require(len(obj(values, field)) <= 32, field)
    size = 0
    for key, value in values.items():
        require(text(value, 256, override=override), field)
        if override:
            require(KEY.fullmatch(key), field)
            size += len(key.encode("utf-8")) + len(value.encode("utf-8"))
    require(size <= 8192, field)


def rules(spec):
    field = "spec.allowedOverrides"
    allowed = obj(spec.get("allowedOverrides", {}), field)
    require(len(allowed) <= 32, field)
    for key, rule in allowed.items():
        require(KEY.fullmatch(key) and key in spec.get("inputs", {}), field)
        obj(rule, field)
        require(set(rule) <= {"enum", "pattern", "maxLength"} and ("enum" in rule or "pattern" in rule), field)
        if "enum" in rule:
            values = rule["enum"]
            require(isinstance(values, list) and 1 <= len(values) <= 16, field)
            require(all(text(v, 256, override=True) for v in values), field)
            require(len(set(values)) == len(values), field)
        if "pattern" in rule:
            require(text(rule["pattern"], 128, required=True), field)
        if "maxLength" in rule:
            require(type(rule["maxLength"]) is int and 1 <= rule["maxLength"] <= 256, field)


def stack(spec, status):
    source = obj(spec.get("sourceRef"))
    require(all(text(source.get(k), 512, required=True) for k in ("repository", "path")))
    inputs(spec.get("inputs", {}), "spec.inputs")
    rules(spec)
    execution = obj(status.get("execution", {}), "status.execution")
    # A terminal request may have disappeared while its frozen inputs remain.
    if "workflow" in execution or "runRequest" in execution:
        require("intent" in execution, "status.execution.intent")
    if "runRequest" in execution or "runRequest" in obj(execution.get("intent", {})):
        require("baseIntent" in execution, "status.execution.baseIntent")
    for owner, name, field in (
        (execution, "intent", "status.execution.intent"),
        (execution, "baseIntent", "status.execution.baseIntent"),
        (status, "deletionIntent", "status.deletionIntent"),
    ):
        if name in owner:
            inputs(obj(owner[name], field).get("inputs"), field)


def request(spec):
    ref = obj(spec.get("stackRef"))
    require(text(ref.get("name"), 253, required=True) and text(ref.get("uid"), 128, required=True))
    require(type(ref.get("generation")) is int and ref["generation"] > 0)
    inputs(spec.get("runtimeOverrides", {}), "spec.runtimeOverrides", override=True)


def check(data):
    doc = obj(data)
    require(doc.get("apiVersion") == "v1" and doc.get("kind") == "List" and isinstance(doc.get("items"), list))
    meta = obj(doc.get("metadata", {}))
    remaining = meta.get("remainingItemCount", 0)
    require(meta.get("continue", "") == "" and type(remaining) is int and remaining == 0, "incomplete-list")
    seen, uids = set(), set()
    stacks = 0
    for item in doc["items"]:
        require(obj(item).get("apiVersion") == "iacstack.io/v1alpha1")
        kind = item.get("kind")
        require(kind in ("IaCStack", "IaCStackRunRequest"))
        metadata = obj(item.get("metadata"))
        require(all(text(metadata.get(key), limit, required=True) for key, limit in (
            ("namespace", 63), ("name", 253), ("uid", 128))))
        identity = kind, metadata["namespace"], metadata["name"]
        require(identity not in seen and metadata["uid"] not in uids, "duplicate-item")
        seen.add(identity)
        uids.add(metadata["uid"])
        spec, status = obj(item.get("spec")), obj(item.get("status", {}))
        if kind == "IaCStack":
            stack(spec, status)
            stacks += 1
        else:
            request(spec)
    return stacks, len(seen) - stacks


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique,
                          parse_float=finite, parse_constant=finite)
        stacks, requests = check(data)
    except Blocked as error:
        print(f"BLOCK legacy-inputs field={error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError, OverflowError):
        print("BLOCK legacy-inputs field=invalid-json", file=sys.stderr)
        return 1
    print(f"PASS legacy-inputs stacks={stacks} requests={requests}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
