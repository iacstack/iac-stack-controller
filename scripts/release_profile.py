# SPDX-License-Identifier: Apache-2.0
"""Single distribution boundary shared by workflow, packaging and verification."""
import re
import sys


def native(version):
    match = re.fullmatch(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-(?:alpha|beta|rc)\.(?:0|[1-9][0-9]*))?", version)
    if not match:
        raise ValueError("Exact release version required")
    return tuple(map(int, match.groups())) >= (0, 8, 6)


if __name__ == "__main__":
    print("native" if native(sys.argv[1]) else "legacy")
