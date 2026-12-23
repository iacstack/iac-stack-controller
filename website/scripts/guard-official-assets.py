#!/usr/bin/env python3
"""Exclude unused optional assets only from guarded official Hugo build output."""
# SPDX-License-Identifier: AGPL-3.0-only
import argparse
import json
from pathlib import Path
import re
import subprocess

OPTIONAL = ("js/deflate.js", "js/prism.js", "css/prism.css")


def check_config(config):
    params = config.get("params", {})
    plantuml = params.get("plantuml", {})
    if not isinstance(plantuml, dict) or plantuml.get("enable", False) is not False:
        raise ValueError("Official output requires reviewed PlantUML terms before enabling that feature")
    if params.get("prism_syntax_highlighting", False) is not False:
        raise ValueError("Official output requires reviewed Prism terms before enabling that feature")


def filter_output(output, configs):
    for config in configs:
        check_config(config)
    output = output.resolve()
    # Check all actual output consumers before deleting any file. The optional
    # upstream feature sources remain untouched in their theme/module repository.
    for file in output.rglob("*"):
        if file.suffix not in (".html", ".js", ".css") or file.relative_to(output).as_posix() in OPTIONAL:
            continue
        if file.is_symlink() or not file.resolve().is_relative_to(output):
            raise ValueError("Unexpected output link")
        content = file.read_text(errors="strict")
        if re.search(r"deflate\.js|prism\.js|prism\.css|\bdeflate\s*\(|\bPrism\.", content):
            raise ValueError("Optional asset still has an output consumer: "+str(file.relative_to(output)))
    removed = []
    for name in OPTIONAL:
        file = output/name
        if file.is_symlink() or not file.resolve().is_relative_to(output):
            raise ValueError("Optional output path escapes destination")
        if file.is_file():
            file.unlink()
            removed.append(name)
    return removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, default=Path("public"))
    parser.add_argument("--hugo", default="hugo")
    parser.add_argument("--base-url")
    args = parser.parse_args()
    command = [args.hugo, "config", "--format", "json", "--printZero"]
    if args.base_url:
        command += ["--baseURL", args.base_url]
    config = json.loads(subprocess.check_output(command, cwd=args.site, text=True))
    configs = [config]
    for language in config.get("languages", {}):
        configs.append(json.loads(subprocess.check_output(command+["--lang", language], cwd=args.site, text=True)))
    removed = filter_output(args.site/args.output, configs)
    print("Official output: excluded unused optional assets: "+", ".join(removed))


if __name__ == "__main__":
    main()
