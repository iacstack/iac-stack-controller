#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
[[ $(plan_id) == "$1" ]]
iacstack authorization request --token "$1"
