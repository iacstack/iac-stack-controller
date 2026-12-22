#!/usr/bin/env bash
source /opt/policy/scripts/common.sh
cp -R /opt/policy/module /workspace/module
iacstack resolve --reference "$IACSTACK_SOURCE_REVISION" --binding "$binding"
