#!/bin/sh
# Install only into vacant hook slots; never alter an existing hook.
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"
hooks=$(git rev-parse --git-path hooks)
mkdir -p "$hooks"
for hook in post-merge post-rewrite pre-push; do
    target=$hooks/$hook
    if [ -e "$target" ] || [ -L "$target" ]; then
        echo "Skipping existing $target; see docs/GRAPHIFY_HOOKS.md for integration." >&2
        continue
    fi
    # noclobber avoids replacing a hook created concurrently.
    if (set -C; umask 022; cat > "$target" <<'HOOK'
#!/bin/sh
root=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
helper=$root/scripts/graphify-hook-update.sh
if [ -f "$helper" ]; then
    sh "$helper" "${0##*/}" "$@"
else
    echo "graphify hook: helper missing; graph not updated." >&2
fi
exit 0
HOOK
    ); then
        chmod +x "$target"
        echo "Installed $target"
    else
        echo "Could not install $target; existing hook was not replaced." >&2
    fi
done
