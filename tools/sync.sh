#!/bin/sh
set -eu
# Publish the same commit to both mirrors. Never force-push.
cd "$(git rev-parse --show-toplevel)"
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "Commit staged and working-tree changes first." >&2
  exit 1
fi
target=$(git rev-parse --verify refs/heads/main)
for remote in origin gitee; do
  git push "$remote" "$target:refs/heads/main"
done
for remote in origin gitee; do
  remote_head=$(git ls-remote --exit-code "$remote" refs/heads/main | cut -f1)
  test "$remote_head" = "$target"
done
echo "Both remotes match $target"
