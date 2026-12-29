#!/usr/bin/env bash
# Commit what a pipeline run produced and push it to main, surviving the case
# where another run (or a person) pushed first.
#
#   publish_push.sh <pathspec> <commit message> <command that regenerates the files...>
#
# Normal race: rebase onto the new main and push again. If the rebase conflicts,
# abort it, start again from the new main and regenerate the files, so nobody
# else's change is overwritten with stale output (never -X theirs).
# Exit 0: pushed, or nothing to publish. Exit 1: not pushed.
# Sets pushed=true|false in $GITHUB_OUTPUT.
set -uo pipefail
pathspec=$1; message=$2; shift 2
out=${GITHUB_OUTPUT:-/dev/null}
attempts=${PUSH_ATTEMPTS:-5}

commit() {  # returns 1 when there is nothing to commit
  git add -- $pathspec
  git diff --cached --quiet && return 1
  git commit -q -m "$message" || { echo "::error::git commit failed."; exit 1; }
}
nothing() { echo "No change to publish."; echo "pushed=false" >> "$out"; exit 0; }

commit || nothing
for i in $(seq 1 "$attempts"); do
  if git pull --rebase -q origin main; then
    if git push -q origin HEAD:main; then echo "pushed=true" >> "$out"; exit 0; fi
    echo "Push attempt $i was rejected."
  else
    git rebase --abort 2>/dev/null || true
    if git fetch -q origin main && git reset -q --hard origin/main; then
      echo "Attempt $i hit a conflict; regenerating on top of the new main."
      "$@" || { echo "::error::Regenerating after a conflict failed."; exit 1; }
      commit || nothing
      continue   # rebase/push the fresh commit on the next pass
    fi
    echo "Attempt $i could not reach main."
  fi
  sleep $(( i * ${PUSH_BACKOFF:-3} + RANDOM % (${PUSH_BACKOFF:-3} + 1) ))
done
echo "::error::Could not push to main after $attempts attempts."
exit 1
