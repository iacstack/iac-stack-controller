#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import json, os, subprocess
req = json.loads(os.environ["INTENT"])
subprocess.run(["iacstack","resolve","--reference","v1","--binding","local"],check=True)
cmd = ["iacstack","progress","--phase","Running"]
if req.get("pinnedReference"):
    cmd.append("--drift-detected")
subprocess.run(cmd,check=True)
subprocess.run(["iacstack","authorization","request","--token",req["workflow"]],check=True)
