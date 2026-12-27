#!/usr/bin/env bash
# Only on a test branch. Keeps a measurement's readings on ONE private branch of the state repository, never on its main.
#   keep_private.sh start <branch> <folder in state> <local folder>   bring what an earlier run read, or make the branch
#   keep_private.sh save  <branch> <folder in state> <local folder>   commit and push it, three tries, then read it back
# Nothing of the files is printed. When it cannot be known whether the branch exists, it stops: starting empty would ask
# Claude everything over again.
set -euo pipefail
do=$1 branch=$2 there=$3 here=$4
[ "$branch" != main ] || { echo "never main" >&2; exit 1; }
mkdir -p "$here"
if [ "$do" = start ]; then
  code=0; git -C state ls-remote --exit-code origin "refs/heads/$branch" > /dev/null 2>&1 || code=$?
  if [ "$code" = 0 ]; then
    git -C state fetch -q origin "refs/heads/$branch"
    git -C state checkout -q -B "$branch" FETCH_HEAD
    if compgen -G "state/$there/*.json" > /dev/null; then cp state/"$there"/*.json "$here"/; fi
    echo "goes on from the branch $branch"
  elif [ "$code" = 2 ]; then
    git -C state checkout -q -b "$branch"; echo "the branch $branch is new"
  else
    echo "STOPPED: the private branch could not be looked up" >&2; exit 1
  fi
  exit 0
fi
[ "$do" = save ] || { echo "start or save" >&2; exit 1; }
compgen -G "$here/*.json" > /dev/null || { echo "nothing to keep"; exit 0; }
[ "$(git -C state branch --show-current)" = "$branch" ] || { echo "STOPPED: not on $branch" >&2; exit 1; }
mkdir -p "state/$there"; cp "$here"/*.json "state/$there"/
cd state
git add -- "$there"
git diff --cached --quiet || git -c user.name=nba-rumors-bot -c user.email=nba-rumors-bot@users.noreply.github.com commit -qm "$branch: readings"
for try in 1 2 3; do
  git push -q origin "HEAD:refs/heads/$branch" > /dev/null 2>&1 || true
  if [ "$(git ls-remote origin "refs/heads/$branch" 2> /dev/null | cut -f1)" = "$(git rev-parse HEAD)" ]; then echo "kept on $branch"; exit 0; fi
  sleep "${KEEP_WAIT:-20}"
done
echo "NOT KEPT: the push to $branch failed three times" >&2; exit 1
