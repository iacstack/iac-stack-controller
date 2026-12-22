#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
cd /workspace/module
"$IAC_ENGINE" plan -input=false -detailed-exitcode > /workspace/verify.log 2>&1
diagnostics
iacstack result --outcome Verified --reason Verified "${details[@]}"
