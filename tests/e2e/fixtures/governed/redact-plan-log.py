#!/usr/bin/env python3
"""Oculta cópias de valores sensíveis na renderização nativa do plano."""
import json
from pathlib import Path
import re
import sys


def sensitive_values(value, mask):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from sensitive_values(child, mask.get(key) if isinstance(mask, dict) else mask)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            child_mask = mask[index] if isinstance(mask, list) and index < len(mask) else mask is True
            yield from sensitive_values(child, child_mask)
    elif mask is True and value not in (None, ""):
        yield value


def change_documents(plan):
    for section in ("resource_changes", "resource_drift"):
        for entry in plan.get(section, []):
            yield entry["change"]
    yield from plan.get("output_changes", {}).values()


def redact(text, plan):
    patterns = set()
    for change in change_documents(plan):
        for side in ("before", "after"):
            for value in sensitive_values(change.get(side), change.get(f"{side}_sensitive")):
                quoted = json.dumps(value, ensure_ascii=False)
                if isinstance(value, str):
                    hcl_quoted = quoted.replace("${", "$${").replace("%{", "%%{")
                    patterns.update(map(re.escape, (quoted, hcl_quoted)))
                    if "\n" in value and value.strip():
                        patterns.add(r"\r?\n[ \t]*".join(map(re.escape, value.splitlines())))
                    elif len(value) >= 8:
                        patterns.add(re.escape(value))
                else:
                    patterns.add(r"(?<![\w./:-])" + re.escape(quoted) + r"(?![\w./:-])")
    if not patterns:
        return text
    pattern = "|".join(sorted(patterns, key=lambda part: (-len(part), part)))
    return re.sub(pattern, "(sensitive value)", text)


if __name__ == "__main__":
    plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    sys.stdout.write(redact(sys.stdin.read(), plan))
