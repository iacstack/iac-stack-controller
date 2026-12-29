#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Fetch once. The approval and apply use this exact checkout on the shared workspace.
git init -q "$WORK_DIR/source"
git -C "$WORK_DIR/source" sparse-checkout set -- "$module"
# A retry or drift check may already be bound to an immutable commit.
ref="${pinned:-$version}"
if [[ "$ref" == latest ]]; then
  [[ "$operation" == apply ]]
  ref=refs/heads/main
fi
GIT_TERMINAL_PROMPT=0 git -C "$WORK_DIR/source" fetch -q --depth 1 "$repo" "$ref"
git -C "$WORK_DIR/source" checkout -q --detach FETCH_HEAD
check_revision
