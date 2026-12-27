#!/usr/bin/env bash
# Only on the branch runner-test/d138-titles. Keeps the D138 measurement on ONE private branch of the state repository, calib-d138,
# in one folder. Never its main, never another branch, never a forced push. Nothing of the files is printed.
#   start   bring what an earlier run kept, or make the branch; refuses while the mark of an earlier run stands
#   open    label|system: the mark, on the private branch, that Claude is about to be asked; not kept = nothing is asked
#   save    keep what there is now, and read it back; the mark stays
#   close   only when everything was kept and scripts/d138_count.py accounts for every call: take the mark away
# The mark is never taken away in doubt. A run that failed, was stopped by the limit, was cancelled or died leaves it, and then no
# later run asks Claude anything until the owner has decided and the mark is taken from the private branch by hand.
set -euo pipefail
branch=calib-d138 there=nba/eval/calib/stage1 here=out
count() { "${PYTHON:-python}" "$(dirname "${BASH_SOURCE[0]}")/d138_count.py" "$@"; }
mkdir -p "$here"

copy() {                                               # every file, compared after it: a copy that failed is never taken for one
  local f
  for f in "$1"/*.json "$1"/*.md; do
    [ -e "$f" ] || continue
    cp "$f" "$2"/ && cmp -s "$f" "$2/${f##*/}" || { echo "STOPPED: a file could not be copied" >&2; exit 1; }
  done
}

save() {
  [ "$(git -C state branch --show-current)" = "$branch" ] || { echo "STOPPED: not on $branch" >&2; exit 1; }
  mkdir -p "state/$there"
  copy "$here" "state/$there"
  git -C state add -A -- "$there"
  [ -z "$(git -C state status --porcelain -- . ":(exclude)$there")" ] || { echo "STOPPED: something outside $there changed" >&2; exit 1; }
  git -C state diff --cached --quiet \
    || git -C state -c user.name=nba-rumors-bot -c user.email=nba-rumors-bot@users.noreply.github.com commit -qm "$branch: readings"
  for try in 1 2 3; do
    git -C state push -q origin "HEAD:refs/heads/$branch" > /dev/null 2>&1 || true
    if [ "$(git -C state ls-remote origin "refs/heads/$branch" 2> /dev/null | cut -f1)" = "$(git -C state rev-parse HEAD)" ]; then
      echo "kept on $branch"; return 0
    fi
    sleep "${KEEP_WAIT:-20}"
  done
  echo "NOT KEPT: the push to $branch failed three times" >&2; exit 1
}

case "${1:-}" in
  start)
    code=0; git -C state ls-remote --exit-code origin "refs/heads/$branch" > /dev/null 2>&1 || code=$?
    if [ "$code" = 0 ]; then
      git -C state fetch -q origin "refs/heads/$branch"
      git -C state checkout -q -B "$branch" FETCH_HEAD
      copy "state/$there" "$here"
      [ ! -e "$here/open.json" ] || { echo "STOPPED: the mark of an earlier run stands; only the owner's decision goes on from here" >&2; exit 1; }
      count begin
      echo "goes on from $branch"
    elif [ "$code" = 2 ]; then
      git -C state checkout -q -b "$branch"; echo "$branch is new"
    else
      echo "STOPPED: the private branch could not be looked up" >&2; exit 1
    fi ;;
  open) count mark "${2:-}"; save ;;
  save) save ;;
  close)
    save                                               # what was read is on the private branch, read back, before the count is judged
    count check
    rm -f "$here/open.json" "state/$there/open.json"
    save ;;
  *) echo "start, open, save or close" >&2; exit 1 ;;
esac
