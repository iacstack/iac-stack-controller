#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
cd /workspace/module
"$IAC_ENGINE" init -input=false -backend-config=namespace=iac-policy-state "-backend-config=secret_suffix=$stack" > /workspace/init.log 2>&1
code=0
"$IAC_ENGINE" plan -input=false -detailed-exitcode -out=/workspace/change.plan > /workspace/plan.log 2>&1 || code=$?
[[ "$code" == 0 || "$code" == 2 ]]
"$IAC_ENGINE" show -json /workspace/change.plan > /workspace/plan.json
printf '%s' "$code" > /workspace/plan-exit
plan_id > /tmp/plan-id
