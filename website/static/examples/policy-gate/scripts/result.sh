#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
diagnostics
iacstack result --outcome "$1" --reason "$2" "${details[@]}"
