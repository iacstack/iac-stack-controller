#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
diagnostics
iacstack progress --phase Waiting --reason ManualApproval "${details[@]}"
