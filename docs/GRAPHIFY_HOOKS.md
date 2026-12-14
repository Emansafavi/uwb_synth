# Local Graphify Git hooks

Run `sh scripts/install-graphify-hooks.sh` from this checkout to install the
hooks. Each clone needs its own installation. The installer respects Git's
effective `core.hooksPath` and skips existing hooks (including symlinks); it
does not change Git configuration or overwrite them. Re-running it is safe.

The hooks run `graphify update .` from the worktree root after a merge
(`post-merge`, including a fast-forward pull), after a rebase (`post-rewrite`
with the `rebase` argument), and before a push (`pre-push`). These events also
occur outside `git pull`. A pull with no merge or rewrite, a failed operation,
and an up-to-date rebase may not trigger a refresh. The update runs
synchronously and can delay Git. It uses the current working tree, including
uncommitted changes, not necessarily the exact commits being pushed.

Install the `graphify` CLI separately and ensure it is on Git's `PATH`.
Updates are local code/AST extraction, not semantic re-extraction of documents
or images; they do not guarantee a completely fresh graph. Graphify may refuse
to shrink a graph after deletions: review and perform a deliberate manual
rebuild if needed. No forced update is used. Missing Graphify or a failed update
prints a warning and never blocks Git. Output under `graphify-out/` can change;
the hooks do not stage, commit, or push it. Because pre-push occurs after commits
are made, any newly generated changes are not part of that push automatically.

If a hook already exists, preserve its behavior and manually invoke the helper
from it, for example `sh "$root/scripts/graphify-hook-update.sh" pre-push`,
where `root=$(git rev-parse --show-toplevel)`. For post-rewrite pass its first
argument too: `sh "$root/scripts/graphify-hook-update.sh" post-rewrite "$1"`.
The helper does not consume hook stdin, so existing pre-push and post-rewrite
hooks can still read Git's input. Preserve the existing hook's exit status and
its own failure policy. To remove an installed hook, inspect it first and delete
only the matching Graphify wrapper from the effective hooks directory.

The built-in `graphify hook install` has a broader scope; this setup deliberately
does not use it or install a post-commit hook.
