#!/bin/bash
# compile_head.sh [REPO...]: compile the COMMITTED state (git archive HEAD) of each repo with python -m compileall, so a hunk that landed in the wrong place on a dirty shared tree
# (IndentationError in the commit but not in the working tree) is found. Default repos: rvt-ballet, savegate, rvt-research. Exit 1 when any repo fails. Read-only, temp dir removed.
repos=("$@"); [ ${#repos[@]} -eq 0 ] && repos=(~/src/rvt-ballet ~/src/savegate ~/rvt-research); rc=0
for r in "${repos[@]}"; do
  t=$(mktemp -d); git -C "$r" archive HEAD | tar -x -C "$t"
  out=$(python3 -m compileall -q -x 'rvt_datum\.py' "$t" 2>&1 | grep -E "Error|error" | head -3)
  if [ -n "$out" ]; then echo "FAIL $r ($(git -C "$r" rev-parse --short HEAD)): $out"; rc=1; else echo "ok   $r ($(git -C "$r" rev-parse --short HEAD))"; fi
  rm -rf "$t"
done; exit $rc
