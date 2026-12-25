"""Project the lab's two public values, never an arbitrary extra-vars map."""

import json
import os
import re
import sys


def strict_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError
    return values


def project(envelope, revision):
    intent = envelope["intent"]
    if (intent["stack"], intent["namespace"], intent["operation"]) != ("ansible-nginx", "platform-system", "apply"):
        raise ValueError
    source = intent["sourceRef"]
    if (source["repository"], source["path"], source.get("version")) != (
        "https://github.com/iacstack/iac-stack-controller.git", "labs/ansible-kind", revision
    ):
        raise ValueError
    inputs = intent.get("inputs", {})
    if not isinstance(inputs, dict) or inputs.keys() - {"lab_heading", "lab_show_title"}:
        raise ValueError
    heading = inputs.get("lab_heading", "managed-by-ansible")
    show_title = inputs.get("lab_show_title", True)
    if not isinstance(heading, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]{0,39}", heading):
        raise ValueError
    if not isinstance(show_title, bool):
        raise ValueError
    return {"lab_heading": heading, "lab_show_title": show_title}


if __name__ == "__main__":
    try:
        data = project(json.load(sys.stdin, object_pairs_hook=strict_object), os.environ["LAB_REVISION"])
        fd = os.open(sys.argv[1], os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream)
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, TypeError, ValueError):
        sys.exit("Invalid lab target, extra variables or private file")
