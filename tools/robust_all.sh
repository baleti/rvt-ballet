#!/bin/bash
# robust_all.sh OUT.jsonl : tools/robust.py over every corpus file, one process per file (sequential, 30 min cap each)
out=$1; : > "$out"
for f in $(ls ~/rvt-research/corpus/*/*.rvt ~/rvt-research/corpus/*/*.rte 2>/dev/null); do
  timeout 1800 python "$(dirname "$0")/robust.py" "$f" 3 3 >> "$out" 2>>"${out%.jsonl}.err" || echo "{\"file\": \"$f\", \"error\": \"process exit $?\"}" >> "$out"
done
echo DONE >> "${out%.jsonl}.err"
