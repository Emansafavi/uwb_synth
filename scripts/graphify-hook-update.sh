#!/bin/sh
# Git hook helper: never interfere with the Git operation.
if [ "${1-}" = post-rewrite ] && [ "${2-}" != rebase ]; then
    exit 0
fi

root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
if ! command -v graphify >/dev/null 2>&1; then
    echo "graphify hook: graphify not found; graph not updated." >&2
    exit 0
fi
if ! (cd "$root" && graphify update . </dev/null); then
    echo "graphify hook: update failed; Git will continue and the graph may be stale." >&2
fi
exit 0
