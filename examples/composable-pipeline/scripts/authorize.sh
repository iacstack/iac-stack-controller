#!/usr/bin/env bash
# Requests technical authorization for the specified saved plan.
set -euo pipefail
umask 077

# The WorkflowTemplate decides whether to call this step.
iacstack authorization request --token "${TOKEN:?missing saved plan identity}"
