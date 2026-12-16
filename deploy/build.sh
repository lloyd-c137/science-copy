#!/bin/sh
# Package committed server code and static resources only.
set -eu
cd "$(git rev-parse --show-toplevel)"
output=${1:?Supply an absolute path for the archive}
case "$output" in /*) ;; *) echo "Use an absolute output path" >&2; exit 1 ;; esac
test ! -e "$output"
git diff --quiet HEAD -- proposal_app skills docs/agent.md deploy
git archive --format=tar.gz -o "$output" HEAD -- proposal_app skills docs/agent.md deploy/classroom.env.example ':!proposal_app/test*'
git rev-parse HEAD
shasum -a 256 "$output"
